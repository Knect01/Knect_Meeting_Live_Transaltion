"""
LiveKit audio pipeline for real-time speech-to-speech translation.
VB-CABLE mode; works for any participant (no hardcoded identity).
- Capture local mic @ 48 kHz mono int16 for ASR (no LiveKit subscribe).
- Translate via LibreTranslate.
- TTS via macOS 'say' @ 48 kHz mono PCM16.
- Play TTS to VB-CABLE output; browser publishes VB-CABLE mic to room.
- inputLang/outputLang/gender come from the metadata of whoever connects.
- ASR session rebuilds when settings change or user reconnects.
"""

import asyncio
import json
import logging
import numpy as np
import signal
import subprocess
import tempfile
import os
import wave
import time
import sounddevice as sd
from pathlib import Path

from livekit import rtc
from livekit.api import AccessToken, VideoGrants
from vosk import SetLogLevel

from transcribe import ModelManager, StreamingTranscriptionSession
from translation import TranslationPipeline

# ============ VAD TOGGLE ============
USE_VAD = False
# ====================================

if USE_VAD:
    from vad import VADProcessor

SetLogLevel(-1)

# LiveKit configuration
LIVEKIT_URL = "ws://localhost:7880"
LIVEKIT_API_KEY = "devkey"
LIVEKIT_API_SECRET = "pnCh9Cw13Zh4nMP_ZBZBQiFDoIaKuWHxz1B4MToCBrQ="
ROOM_NAME = "knect-translation-room"
BOT_IDENTITY = "knect-translator-bot"

# Vosk model paths (verify these exist)
MODEL_PATHS = {
    "en": "vosk_models/vosk-model-small-en-in-0.4",
    "hi": "vosk_models/vosk-model-small-hi-0.22",
    "es": "vosk_models/vosk-model-small-es-0.22",
    "fr": "vosk_models/vosk-model-small-fr-0.22",
}

# CoreAudio devices
PHYSICAL_MIC = "MacBook Air Microphone"
VBCABLE_OUTPUT = "VB-Cable"

# Globals
model_manager = ModelManager(MODEL_PATHS)
translation_pipeline = TranslationPipeline()
shutdown_event = asyncio.Event()

# Live settings from participant metadata (no hardcoding)
CURRENT_SETTINGS = {
    "inputLang": "en",
    "outputLang": "hi",
    "gender": "female",
}
SETTINGS_CHANGED = asyncio.Event()

# Audio queues
MIC_48K_Q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=100)  # 2s @ 20ms frames
TTS_Q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=200)

# Dedup
last_phrase = ""
last_phrase_time = 0.0
DEDUP_WINDOW_S = 2.0

# System voices discovery
VOICE_LIST = []    # [{"name": str, "lang": str}]
VOICE_CACHE = {}   # (lang, gender) -> name

# Candidate voices per language/gender (installed set)
VOICE_CANDIDATES = {
    ("en", "female"): ["Samantha", "Victoria", "Serena"],
    ("en", "male"):   ["Alex", "Daniel", "Fred"],
    ("hi", "female"): ["Lekha", "Veena"],
    ("hi", "male"):   ["Neel", "Alex"],
    ("es", "female"): ["Monica", "Luciana", "Paulina"],
    ("es", "male"):   ["Diego", "Diego"],
    ("fr", "female"): ["Amelie", "Virginie"],
    ("fr", "male"):   ["Eddy", "Remy"],
}

def list_system_voices():
    """Populate VOICE_LIST with installed voices and language tags."""
    global VOICE_LIST
    if VOICE_LIST:
        return
    try:
        out = subprocess.check_output(["say", "-v", "?"], text=True, timeout=5)
        voices = []
        for line in out.splitlines():
            parts = line.split()
            if not parts:
                continue
            name = parts[0]
            lang = ""
            for tok in parts[1:3]:
                if "_" in tok or tok.lower() in ("en", "fr", "es", "hi"):
                    lang = tok
                    break
            voices.append({"name": name, "lang": lang})
        VOICE_LIST = voices
    except Exception as e:
        print(f"[Voice] Could not list voices: {e}")
        VOICE_LIST = []

def resolve_voice(lang: str, gender: str) -> str:
    """Resolve to an installed macOS voice for (lang, gender) with fallbacks."""
    key = (lang, gender)
    if key in VOICE_CACHE:
        return VOICE_CACHE[key]
    list_system_voices()
    for cand in VOICE_CANDIDATES.get(key, []):
        if any(v["name"] == cand for v in VOICE_LIST):
            VOICE_CACHE[key] = cand
            return cand
    lp = lang.lower()
    for v in VOICE_LIST:
        if v["lang"].lower().startswith(lp):
            VOICE_CACHE[key] = v["name"]
            return v["name"]
    VOICE_CACHE[key] = "Samantha"
    return "Samantha"

def say_synthesize_48k(text: str, voice_name: str) -> bytes:
    """Synthesize to 48kHz mono PCM16 via 'say' + 'afconvert'."""
    try:
        with tempfile.NamedTemporaryFile(suffix='.aiff', delete=False) as tf_aiff, \
             tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tf_wav:
            aiff_file = tf_aiff.name
            wav_file = tf_wav.name
        subprocess.run(['say', '-v', voice_name, '-o', aiff_file, text], check=True)
        subprocess.run(['afconvert', '-f', 'WAVE', '-d', 'I16@48000', '-c', '1', aiff_file, wav_file], check=True)
        with wave.open(wav_file, 'rb') as wf:
            if not (wf.getframerate() == 48000 and wf.getnchannels() == 1 and wf.getsampwidth() == 2):
                raise ValueError("Unexpected audio format after conversion")
            raw = wf.readframes(wf.getnframes())
        os.unlink(aiff_file)
        os.unlink(wav_file)
        return raw
    except Exception as e:
        print(f"[TTS] Synthesis error: {e}")
        return b''

async def mic_capture_task():
    """Capture local mic at 48kHz mono int16; packetize into 20ms frames."""
    frame_bytes = 960 * 2
    buf = bytearray()
    def cb(indata, frames, time_info, status):
        if status:
            print(f"[MIC] Status: {status}")
        buf.extend(indata.tobytes())
        while len(buf) >= frame_bytes:
            pkt = bytes(buf[:frame_bytes])
            del buf[:frame_bytes]
            try:
                MIC_48K_Q.put_nowait(pkt)
            except asyncio.QueueFull:
                try:
                    MIC_48K_Q.get_nowait()
                except:
                    pass
    print(f"[MIC] Opening input: {PHYSICAL_MIC} @ 48kHz mono int16")
    stream = sd.InputStream(device=PHYSICAL_MIC, samplerate=48000, channels=1, dtype='int16', callback=cb)
    with stream:
        while not shutdown_event.is_set():
            await asyncio.sleep(0.05)

async def asr_pipeline_task():
    """ASR pipeline that rebuilds when CURRENT_SETTINGS['inputLang'] changes."""
    active_input = CURRENT_SETTINGS["inputLang"]
    p = Path(MODEL_PATHS.get(active_input, ""))
    if p.is_dir():
        model_manager.load_model(active_input)
        print(f"[model] Loading '{active_input}'...")
        print(f"[model] ✅ Loaded")
        transcriber = model_manager.get_transcriber(active_input, sample_rate=16000)
    else:
        print(f"[model] ⚠️ Missing model for '{active_input}' at {p}")
        transcriber = None
    phrase_q: asyncio.Queue[str] = asyncio.Queue()
    def on_phrase_ready(phrase_text: str):
        try:
            phrase_q.put_nowait(phrase_text)
        except:
            pass
    session = StreamingTranscriptionSession(
        transcriber=transcriber,
        on_phrase=on_phrase_ready,
        on_partial=None,
        on_utterance_end=None
    ) if transcriber else None

    while not shutdown_event.is_set():
        if SETTINGS_CHANGED.is_set():
            SETTINGS_CHANGED.clear()
            req_input = CURRENT_SETTINGS["inputLang"]
            req_path = Path(MODEL_PATHS.get(req_input, ""))
            if req_input != active_input:
                if req_path.is_dir():
                    try:
                        print(f"[model] Loading '{req_input}'...")
                        model_manager.load_model(req_input)
                        transcriber = model_manager.get_transcriber(req_input, sample_rate=16000)
                        session = StreamingTranscriptionSession(
                            transcriber=transcriber,
                            on_phrase=on_phrase_ready,
                            on_partial=None,
                            on_utterance_end=None
                        )
                        active_input = req_input
                        print(f"[model] ✅ Loaded")
                        print(f"[ASR] Switched inputLang -> '{active_input}'")
                    except Exception as e:
                        print(f"[model] reload error: {e}")
                else:
                    print(f"[model] ❌ Missing model dir for '{req_input}': {req_path}; staying on '{active_input}'")

        frame48 = await MIC_48K_Q.get()
        if not session or not transcriber:
            continue
        arr48 = np.frombuffer(frame48, dtype=np.int16)
        arr16 = arr48[::3].astype(np.int16)
        session.process_frame(arr16.tobytes())

        while not phrase_q.empty():
            text = await phrase_q.get()
            await handle_phrase(text)

async def handle_phrase(text: str):
    """Translate using CURRENT_SETTINGS; synth to VB-CABLE with resolved voice."""
    global last_phrase, last_phrase_time
    if not text or not text.strip():
        return
    now = time.perf_counter()
    if text == last_phrase and (now - last_phrase_time) < DEDUP_WINDOW_S:
        return
    last_phrase, last_phrase_time = text, now

    source_lang = CURRENT_SETTINGS["inputLang"]
    target_lang = CURRENT_SETTINGS["outputLang"]
    gender = CURRENT_SETTINGS["gender"]

    t0 = time.perf_counter()
    res = await translation_pipeline.translate_chunk(
        text=text,
        source_lang=source_lang,
        target_lang=target_lang,
        chunk_id=0,
        identity="local",
    )
    t1 = time.perf_counter()
    if not res.get("success", False):
        print(f"[ASR] Translation failed: {text}")
        return
    translated = res.get("translated", "")
    print(f"[ASR] 🌐 {translated} ({(t1 - t0)*1000:.0f}ms)")

    voice_name = resolve_voice(target_lang, gender)
    s0 = time.perf_counter()
    pcm48 = await asyncio.to_thread(say_synthesize_48k, translated, voice_name)
    s1 = time.perf_counter()
    if not pcm48:
        return
    print(f"[TTS] Synth {(s1 - s0)*1000:.0f}ms")

    frame_bytes = 960 * 2
    for i in range(0, len(pcm48), frame_bytes):
        chunk = pcm48[i:i+frame_bytes]
        if len(chunk) < frame_bytes:
            chunk += b"\x00" * (frame_bytes - len(chunk))
        await TTS_Q.put(chunk)

async def vbcable_playback_task():
    """Keep one persistent VB-CABLE output stream open and play TTS frames."""
    try:
        stream = sd.RawOutputStream(device=VBCABLE_OUTPUT, samplerate=48000, channels=1, dtype='int16')
        stream.start()
        print(f"[VB] ✅ Output stream open -> {VBCABLE_OUTPUT}")
    except Exception as e:
        print(f"[VB] ❌ Failed to open VB-CABLE: {e}")
        return
    base = asyncio.get_event_loop().time()
    n = 0
    try:
        while not shutdown_event.is_set():
            chunk = await TTS_Q.get()
            stream.write(chunk)
            n += 1
            target = base + n * 0.02
            now = asyncio.get_event_loop().time()
            if target > now:
                await asyncio.sleep(target - now)
            else:
                base = now
                n = 0
    except asyncio.CancelledError:
        pass
    finally:
        stream.stop()
        stream.close()
        print("[VB] Closed output stream")

async def main():
    await translation_pipeline.initialize()

    room = rtc.Room()
    @room.on("participant_connected")
    def on_participant_connected(p: rtc.RemoteParticipant):
        base = p.identity.split("__", 1)[0].strip().lower()
        # Ignore a user literally named "human"
        if base == "human":
            print(f"\n🚫 Ignoring settings from '{p.identity}' (blocked identity)\n", flush=True)
            return

        print(f"\n🎯 {p.identity} connected", flush=True)
        new_settings = dict(CURRENT_SETTINGS)

        if p.metadata:
            try:
                meta = json.loads(p.metadata)
                if isinstance(meta, dict):
                    if "inputLang" in meta:
                        new_settings["inputLang"] = str(meta["inputLang"]).lower()
                    if "outputLang" in meta:
                        new_settings["outputLang"] = str(meta["outputLang"]).lower()
                    if "gender" in meta:
                        g = str(meta["gender"]).lower()
                        new_settings["gender"] = "female" if g.startswith("f") else "male"
            except Exception as e:
                print(f"[settings] metadata parse error: {e}")

        changed = any(new_settings[k] != CURRENT_SETTINGS[k] for k in ("inputLang", "outputLang", "gender"))
        CURRENT_SETTINGS.update(new_settings)
        if changed:
            print(f"[settings] input={CURRENT_SETTINGS['inputLang']} output={CURRENT_SETTINGS['outputLang']} gender={CURRENT_SETTINGS['gender']}")
            SETTINGS_CHANGED.set()

    @room.on("participant_disconnected")
    def on_participant_disconnected(p: rtc.RemoteParticipant):
        print(f"\n👋 {p.identity} disconnected", flush=True)

    token = AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET) \
        .with_identity(BOT_IDENTITY) \
        .with_grants(VideoGrants(room_join=True, room=ROOM_NAME)) \
        .to_jwt()

    print(f"\n🔌 Connecting to LiveKit...", flush=True)
    await room.connect(LIVEKIT_URL, token)
    print(f"✅ Bot ready! (no audio subscribe)\n", flush=True)

    tasks = [
        asyncio.create_task(mic_capture_task()),
        asyncio.create_task(asr_pipeline_task()),
        asyncio.create_task(vbcable_playback_task()),
    ]
    try:
        await shutdown_event.wait()
    finally:
        print("\n🛑 Shutting down...", flush=True)
        for t in tasks:
            t.cancel()
        await translation_pipeline.close()
        await room.disconnect()
        print("✅ Cleanup complete\n", flush=True)

def handle_shutdown(signum, frame):
    shutdown_event.set()

if __name__ == "__main__":
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)
    logging.basicConfig(level=logging.WARNING)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
