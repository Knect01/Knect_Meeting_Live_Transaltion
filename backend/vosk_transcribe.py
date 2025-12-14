#!/usr/bin/env python3
import sys
import os
import queue
import sounddevice as sd
import vosk
import json
print(sd.query_devices())
MODEL_PATH = "vosk_models/vosk-model-hi-0.22"
SAMPLE_RATE = 16000

q = queue.Queue()

def audio_callback(indata, frames, time, status):
    if status:
        print(status, file=sys.stderr)
    q.put(bytes(indata))
MIC_DEVICE_INDEX = 1  # Replace 1 with the actual index of "MacBook Air Microphone"

def main():
    if not os.path.exists(MODEL_PATH):
        print(f"Model not found at {MODEL_PATH}")
        print("Please download and unzip the model first.")
        sys.exit(1)

    model = vosk.Model(MODEL_PATH)
    rec = vosk.KaldiRecognizer(model, SAMPLE_RATE)
    
    try:
        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=8000,
            dtype='int16',
            channels=1,
            callback=audio_callback,
            device=1  # <-- Force your mic device index here
        ):

            print("🎤 Start speaking (Ctrl+C to stop)...")
            # rest of the code...

            while True:
                data = q.get()
                if rec.AcceptWaveform(data):
                    res = rec.Result()
                    text = json.loads(res).get("text", "")
                    if text.strip():
                        print(f"✅ {text}")
                else:
                    partial = rec.PartialResult()
                    part_text = json.loads(partial).get("partial", "")
                    if part_text.strip():
                        print(f"🔄 {part_text}", end='\r')
    except KeyboardInterrupt:
        print("\n✅ Stopped")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
