# -*- coding: utf-8 -*-
"""
VAD (Voice Activity Detection) module
Silero VAD (PyTorch) for voice activity detection.
"""

import torch
import numpy as np
from typing import Optional
from collections import deque
from config import VADConfig, AudioConfig
import logging

logger = logging.getLogger(__name__)


class VoiceActivityDetector:
    """
    Voice Activity Detector using Silero VAD
    """

    def __init__(self, vad_config: VADConfig, audio_config: AudioConfig):
        """
        Args:
            vad_config: VAD config
            audio_config: Audio config
        """
        self.config = vad_config
        self.audio_config = audio_config

        # Silero VAD model
        self._model = None
        self._load_model()

        # State
        self._is_speaking = False
        self._speech_frames = 0
        self._silence_frames = 0

        # Audio buffer
        self._audio_buffer: list[bytes] = []

        # Pre-speech ring buffer
        self._pre_speech_buffer: deque[bytes] = deque(maxlen=10)

        # Silero VAD threshold (lower = more sensitive)
        self._threshold = 0.3

    def _load_model(self):
        """Load Silero VAD model"""
        logger.info("Loading Silero VAD model...")
        self._model, _ = torch.hub.load(
            repo_or_dir='snakers4/silero-vad',
            model='silero_vad',
            force_reload=False,
            trust_repo=True
        )
        self._model.eval()
        logger.info("Silero VAD model loaded")

    def unload_model(self):
        """Unload Silero VAD model to free memory"""
        if self._model is not None:
            logger.info("Unloading Silero VAD model...")
            del self._model
            self._model = None
            # CUDAメモリを解放
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            logger.info("Silero VAD model unloaded")

    def load_model(self):
        """Public method to load model"""
        if self._model is None:
            self._load_model()

    @property
    def is_model_loaded(self) -> bool:
        """Check if model is loaded"""
        return self._model is not None

    def reset(self):
        """Reset state"""
        self._is_speaking = False
        self._speech_frames = 0
        self._silence_frames = 0
        self._audio_buffer.clear()
        self._pre_speech_buffer.clear()
        # Reset model state
        if self._model is not None:
            self._model.reset_states()

    def process_frame(self, frame: bytes) -> Optional[bytes]:
        """
        Process audio frame and return speech data when complete

        Args:
            frame: 16bit PCM audio data

        Returns:
            Speech audio data (bytes) when speech ends, None otherwise
        """
        # Convert to float tensor
        audio_int16 = np.frombuffer(frame, dtype=np.int16)
        audio_float = audio_int16.astype(np.float32) / 32768.0
        audio_tensor = torch.from_numpy(audio_float)

        # VAD inference
        try:
            with torch.no_grad():
                speech_prob = self._model(
                    audio_tensor,
                    self.audio_config.sample_rate
                ).item()
        except Exception as e:
            logger.error(f"VAD error: {e}")
            return None

        # Debug: show speech probability (only in debug mode)
        logger.debug(f"VAD prob: {speech_prob:.3f}")

        is_speech = speech_prob > self._threshold

        if not self._is_speaking:
            # Waiting for speech
            self._pre_speech_buffer.append(frame)

            if is_speech:
                self._speech_frames += 1
                if self._speech_frames >= self.config.speech_start_frames:
                    self._is_speaking = True
                    self._audio_buffer.extend(self._pre_speech_buffer)
                    self._pre_speech_buffer.clear()
            else:
                self._speech_frames = 0
        else:
            # During speech
            self._audio_buffer.append(frame)

            if is_speech:
                self._silence_frames = 0
            else:
                self._silence_frames += 1
                if self._silence_frames >= self.config.silence_frames:
                    return self._finalize_speech()

        return None

    def force_finalize(self) -> Optional[bytes]:
        """
        Force finalize speech (when hotkey released)

        Returns:
            Audio data (bytes) if available, None otherwise
        """
        if self._is_speaking and self._audio_buffer:
            return self._finalize_speech()
        return None

    def _finalize_speech(self) -> Optional[bytes]:
        """Finalize speech and return audio data"""
        if not self._audio_buffer:
            self.reset()
            return None

        # Concatenate audio data
        audio_data = b"".join(self._audio_buffer)

        # Check minimum duration
        # 16kHz, 16bit = 2 bytes/sample = 32000 bytes/sec
        bytes_per_ms = (self.audio_config.sample_rate * 2) / 1000
        min_bytes = int(self.config.min_speech_duration_ms * bytes_per_ms)

        if len(audio_data) < min_bytes:
            # Too short, discard
            self.reset()
            return None

        # Reset state
        self.reset()

        return audio_data

    @property
    def is_speaking(self) -> bool:
        """Is currently speaking"""
        return self._is_speaking

    @property
    def buffer_duration_ms(self) -> float:
        """Buffer duration in milliseconds"""
        if not self._audio_buffer:
            return 0.0
        total_bytes = sum(len(f) for f in self._audio_buffer)
        return (total_bytes / 32000) * 1000


def audio_bytes_to_numpy(audio_bytes: bytes) -> np.ndarray:
    """
    Convert bytes to numpy array for Whisper

    Args:
        audio_bytes: 16bit PCM audio data

    Returns:
        float32 numpy array (-1.0 ~ 1.0)
    """
    audio_int16 = np.frombuffer(audio_bytes, dtype=np.int16)
    audio_float32 = audio_int16.astype(np.float32) / 32768.0
    return audio_float32
