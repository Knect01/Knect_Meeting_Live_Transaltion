"""
Real-time streaming transcription with Vosk.
Uses pause-based segmentation with throttled partial updates.
"""

import json
import time
from vosk import Model, KaldiRecognizer
from typing import Optional, Dict, List, Callable
import asyncio

class VoskTranscriber:
    """Low-level Vosk interface for audio processing."""
    
    def __init__(self, model_path: str, sample_rate: int = 16000):
        self.model = Model(model_path)
        self.recognizer = KaldiRecognizer(self.model, sample_rate)
        self.sample_rate = sample_rate
    
    def process_audio(self, pcm_bytes: bytes) -> dict:
        """
        Feed PCM audio to Vosk and get results.
        Returns: {"type": "partial"|"final"|"none", "text": str}
        """
        if self.recognizer.AcceptWaveform(pcm_bytes):
            res = json.loads(self.recognizer.Result())
            text = res.get("text", "").strip()
            if text:
                return {"type": "final", "text": text}
        else:
            partial = json.loads(self.recognizer.PartialResult())
            text = partial.get("partial", "").strip()
            if text:
                return {"type": "partial", "text": text}
        
        return {"type": "none", "text": ""}


class StreamingTranscriptionSession:
    """
    Manages real-time transcription with pause-based segmentation.
    Accumulates words and translates on natural speech pauses.
    """
    
    def __init__(
        self,
        transcriber: VoskTranscriber,
        on_phrase: Optional[Callable[[str], None]] = None,
        on_partial: Optional[Callable[[str], None]] = None,
        on_utterance_end: Optional[Callable[[], None]] = None,
        partial_throttle_ms: int = 300  # Only update partial every 300ms
    ):
        self.transcriber = transcriber
        self.on_phrase = on_phrase  
        self.on_partial = on_partial  
        self.on_utterance_end = on_utterance_end
        
        # State tracking
        self.accumulated_text = ""
        self.last_partial = ""
        self.last_partial_time = 0
        self.partial_throttle_ms = partial_throttle_ms
        
    def process_frame(self, pcm_bytes: bytes):
        """Process audio frame and emit phrases when pauses are detected."""
        result = self.transcriber.process_audio(pcm_bytes)
        
        if result["type"] == "partial":
            self._handle_partial(result["text"])
        elif result["type"] == "final":
            self._handle_final(result["text"])
    
    def _handle_partial(self, current_partial: str):
        """
        Handle partial transcription results with throttling.
        Only update display every N milliseconds to prevent flickering.
        """
        if not current_partial or not self.on_partial:
            return
        
        # Throttle partial updates to prevent terminal spam
        current_time = time.time() * 1000  # Convert to milliseconds
        if current_time - self.last_partial_time < self.partial_throttle_ms:
            return  # Skip this update
        
        # Only show if text changed significantly
        if current_partial != self.last_partial:
            self.on_partial(current_partial)
            self.last_partial = current_partial
            self.last_partial_time = current_time
    
    def _handle_final(self, final_text: str):
        """
        Handle final transcription result (pause detected).
        This is when we send the complete phrase for translation.
        """
        if not final_text:
            return
        
        # Add to accumulated buffer
        if self.accumulated_text:
            self.accumulated_text += " " + final_text
        else:
            self.accumulated_text = final_text
        
        # Send the complete phrase for translation
        if self.on_phrase:
            self.on_phrase(self.accumulated_text)
        
        # Reset for next phrase
        self.accumulated_text = ""
        self.last_partial = ""
        
        # Notify utterance end
        if self.on_utterance_end:
            self.on_utterance_end()


class ModelManager:
    """Manages loading/unloading of Vosk models to optimize RAM usage."""
    
    def __init__(self, model_paths: Dict[str, str]):
        self.model_paths = model_paths
        self.loaded_models: Dict[str, Model] = {}
    
    def load_model(self, lang: str) -> Model:
        """Load model on-demand."""
        if lang not in self.loaded_models:
            start = time.time()
            model_path = self.model_paths.get(lang, self.model_paths.get("en"))
            print(f"[model] Loading '{lang}'...", flush=True)
            self.loaded_models[lang] = Model(model_path)
            print(f"[model] ✅ Loaded in {time.time() - start:.2f}s", flush=True)
        
        return self.loaded_models[lang]
    
    def unload_model(self, lang: str):
        """Unload model to free RAM."""
        if lang in self.loaded_models:
            print(f"[model] Unloading '{lang}'...", flush=True)
            del self.loaded_models[lang]
            import gc
            gc.collect()
    
    def get_transcriber(self, lang: str, sample_rate: int = 16000) -> VoskTranscriber:
        """Get a transcriber for a specific language."""
        model = self.load_model(lang)
        model_path = self.model_paths.get(lang, self.model_paths.get("en"))
        return VoskTranscriber(model_path, sample_rate)
