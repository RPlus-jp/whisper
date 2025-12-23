# -*- coding: utf-8 -*-
"""
Audio Recorder モジュール
マイクからの音声入力を管理し、VADで発話区間を検出します。
"""

import threading
import queue
import logging
from typing import Optional, Callable
import pyaudio

from config import AudioConfig, VADConfig
from vad import VoiceActivityDetector

logger = logging.getLogger(__name__)


class AudioRecorder:
    """
    音声録音クラス
    別スレッドでマイク入力を監視し、発話を検出したらキューに送信します。
    """

    def __init__(
        self,
        audio_config: AudioConfig,
        vad_config: VADConfig,
        output_queue: queue.Queue,
        on_speech_start: Optional[Callable[[], None]] = None,
        on_speech_end: Optional[Callable[[], None]] = None,
        on_volume_update: Optional[Callable[[int], None]] = None,
    ):
        """
        Args:
            audio_config: オーディオ設定
            vad_config: VAD設定
            output_queue: 検出した音声を送信するキュー
            on_speech_start: 発話開始時のコールバック
            on_speech_end: 発話終了時のコールバック
            on_volume_update: ボリューム更新時のコールバック (0-100)
        """
        self.audio_config = audio_config
        self.vad_config = vad_config
        self.output_queue = output_queue
        self.on_speech_start = on_speech_start
        self.on_speech_end = on_speech_end
        self.on_volume_update = on_volume_update

        # VAD初期化
        self.vad = VoiceActivityDetector(vad_config, audio_config)

        # PyAudio初期化
        self._pyaudio: Optional[pyaudio.PyAudio] = None
        self._stream: Optional[pyaudio.Stream] = None

        # スレッド制御
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._active = False  # ホットキーで制御される録音状態
        self._lock = threading.Lock()

        # 状態
        self._was_speaking = False

    def start(self):
        """録音スレッドを開始"""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._record_loop, daemon=True)
        self._thread.start()
        logger.info("Audio recorder started")

    def stop(self):
        """録音スレッドを停止"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None
        logger.info("Audio recorder stopped")

    def activate(self):
        """録音をアクティブにする (ホットキー押下時)"""
        with self._lock:
            if not self._active:
                self._active = True
                self.vad.reset()
                logger.debug("Recording activated")

    def deactivate(self):
        """録音を非アクティブにする (ホットキー解放時)"""
        with self._lock:
            if self._active:
                self._active = False
                # 発話中だった場合は強制終了
                audio_data = self.vad.force_finalize()
                if audio_data:
                    self.output_queue.put(audio_data)
                    if self.on_speech_end:
                        self.on_speech_end()
                logger.debug("Recording deactivated")

    @property
    def is_active(self) -> bool:
        """録音がアクティブかどうか"""
        with self._lock:
            return self._active

    def _record_loop(self):
        """録音ループ (別スレッドで実行)"""
        try:
            self._pyaudio = pyaudio.PyAudio()

            # マイク入力ストリームを開く
            self._stream = self._pyaudio.open(
                format=pyaudio.paInt16,
                channels=self.audio_config.channels,
                rate=self.audio_config.sample_rate,
                input=True,
                input_device_index=self.audio_config.device_index,
                frames_per_buffer=self.audio_config.chunk_size,
            )

            logger.info(
                f"Audio stream opened: {self.audio_config.sample_rate}Hz, "
                f"chunk={self.audio_config.chunk_size}"
            )

            while self._running:
                try:
                    # 音声フレームを読み取り
                    frame = self._stream.read(
                        self.audio_config.chunk_size,
                        exception_on_overflow=False
                    )
                except Exception as e:
                    logger.warning(f"Audio read error: {e}")
                    continue

                # アクティブでなければスキップ
                with self._lock:
                    if not self._active:
                        continue

                # Calculate volume level
                import numpy as np
                audio_np = np.frombuffer(frame, dtype=np.int16)
                vol = np.abs(audio_np).mean()
                logger.debug(f"Audio volume: {vol:.0f}")

                # Call volume callback (normalize to 0-100)
                if self.on_volume_update:
                    # Typical speech volume is 500-3000, max is 32768
                    vol_normalized = min(100, int(vol / 30))
                    self.on_volume_update(vol_normalized)

                # VADで処理
                audio_data = self.vad.process_frame(frame)

                # 発話状態の変化を検知してコールバック
                if self.vad.is_speaking and not self._was_speaking:
                    self._was_speaking = True
                    if self.on_speech_start:
                        self.on_speech_start()
                elif not self.vad.is_speaking and self._was_speaking:
                    self._was_speaking = False

                # 発話が完了したらキューに送信
                if audio_data:
                    self.output_queue.put(audio_data)
                    if self.on_speech_end:
                        self.on_speech_end()

        except Exception as e:
            logger.error(f"Audio recorder error: {e}")
        finally:
            self._cleanup()

    def _cleanup(self):
        """リソースを解放"""
        if self._stream:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

        if self._pyaudio:
            try:
                self._pyaudio.terminate()
            except Exception:
                pass
            self._pyaudio = None


def list_audio_devices():
    """利用可能な音声デバイスを一覧表示"""
    p = pyaudio.PyAudio()
    print("\n=== 利用可能な音声入力デバイス ===")
    for i in range(p.get_device_count()):
        info = p.get_device_info_by_index(i)
        if info["maxInputChannels"] > 0:
            print(f"  [{i}] {info['name']}")
    p.terminate()
    print()
