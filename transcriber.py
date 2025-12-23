# -*- coding: utf-8 -*-
"""
Transcriber モジュール
Faster-Whisperを使用して音声をテキストに変換します。
"""

import threading
import queue
import logging
from typing import Optional, Callable
import numpy as np
import torch

from faster_whisper import WhisperModel

from config import WhisperConfig
from vad import audio_bytes_to_numpy

logger = logging.getLogger(__name__)


class Transcriber:
    """
    音声文字起こしクラス
    別スレッドでWhisper推論を実行し、結果をキューに送信します。
    """

    def __init__(
        self,
        config: WhisperConfig,
        input_queue: queue.Queue,
        output_queue: queue.Queue,
        on_transcribe_start: Optional[Callable[[], None]] = None,
        on_transcribe_end: Optional[Callable[[str], None]] = None,
    ):
        """
        Args:
            config: Whisper設定
            input_queue: 音声データを受け取るキュー
            output_queue: テキストを送信するキュー
            on_transcribe_start: 推論開始時のコールバック
            on_transcribe_end: 推論終了時のコールバック (テキストを引数に取る)
        """
        self.config = config
        self.input_queue = input_queue
        self.output_queue = output_queue
        self.on_transcribe_start = on_transcribe_start
        self.on_transcribe_end = on_transcribe_end

        # Whisperモデル (遅延初期化)
        self._model: Optional[WhisperModel] = None

        # スレッド制御
        self._thread: Optional[threading.Thread] = None
        self._running = False

    def load_model(self):
        """Whisperモデルをロード"""
        logger.info(
            f"Loading Whisper model: {self.config.model_name} "
            f"(device={self.config.device}, compute_type={self.config.compute_type})"
        )
        self._model = WhisperModel(
            self.config.model_name,
            device=self.config.device,
            compute_type=self.config.compute_type,
        )
        logger.info("Whisper model loaded successfully")

    def unload_model(self):
        """Whisperモデルをアンロードしてメモリを解放"""
        if self._model is not None:
            logger.info("Unloading Whisper model...")
            del self._model
            self._model = None
            # CUDAメモリを解放
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            logger.info("Whisper model unloaded, CUDA cache cleared")

    @property
    def is_model_loaded(self) -> bool:
        """モデルがロードされているかどうか"""
        return self._model is not None

    def start(self):
        """推論スレッドを開始"""
        if self._running:
            return

        # モデルが未ロードならロード
        if self._model is None:
            self.load_model()

        self._running = True
        self._thread = threading.Thread(target=self._transcribe_loop, daemon=True)
        self._thread.start()
        logger.info("Transcriber started")

    def stop(self):
        """推論スレッドを停止"""
        self._running = False
        # キューにNoneを送信してブロックを解除
        self.input_queue.put(None)
        if self._thread:
            self._thread.join(timeout=5.0)
            self._thread = None
        logger.info("Transcriber stopped")

    def _transcribe_loop(self):
        """推論ループ (別スレッドで実行)"""
        while self._running:
            try:
                # キューから音声データを取得 (ブロッキング)
                audio_data = self.input_queue.get(timeout=1.0)
            except queue.Empty:
                continue

            # 終了シグナル
            if audio_data is None:
                break

            try:
                # 推論実行
                if self.on_transcribe_start:
                    self.on_transcribe_start()

                text = self._transcribe(audio_data)

                if self.on_transcribe_end:
                    self.on_transcribe_end(text)

                # 有効なテキストなら出力キューに送信
                if text:
                    self.output_queue.put(text)

            except Exception as e:
                logger.error(f"Transcription error: {e}")

    def _transcribe(self, audio_data: bytes) -> str:
        """
        音声データをテキストに変換

        Args:
            audio_data: 16bit PCM音声データ

        Returns:
            認識されたテキスト (空の場合や幻覚の場合は空文字)
        """
        if self._model is None:
            logger.error("Model not loaded")
            return ""

        # バイト列をnumpy配列に変換
        audio_np = audio_bytes_to_numpy(audio_data)

        # 推論実行
        segments, info = self._model.transcribe(
            audio_np,
            language=self.config.language,
            beam_size=self.config.beam_size,
            initial_prompt=self.config.initial_prompt,
            vad_filter=self.config.vad_filter,
            vad_parameters=dict(
                min_silence_duration_ms=300,
                speech_pad_ms=200,
            ),
        )

        # セグメントをテキストに結合
        texts = []
        for segment in segments:
            text = segment.text.strip()
            if text:
                texts.append(text)

        result = "".join(texts)

        # 幻覚フィルタ
        if self._is_hallucination(result):
            logger.debug(f"Filtered hallucination: {result}")
            return ""

        logger.debug(f"Transcribed: {result}")
        return result

    def _is_hallucination(self, text: str) -> bool:
        """
        幻覚 (Hallucination) をフィルタリング

        Args:
            text: チェックするテキスト

        Returns:
            幻覚の場合はTrue
        """
        if not text:
            return True

        # 空白のみ
        if not text.strip():
            return True

        # フィルタリストにマッチ
        for pattern in self.config.hallucination_filters:
            if pattern in text:
                return True

        # 同じ文字の繰り返し (例: "あああああ")
        if len(set(text.replace(" ", ""))) <= 2 and len(text) > 5:
            return True

        return False


def warm_up_model(model: WhisperModel, config: WhisperConfig):
    """
    モデルをウォームアップ (初回推論を高速化)

    Args:
        model: Whisperモデル
        config: Whisper設定
    """
    logger.info("Warming up model...")
    # 短い無音でウォームアップ
    dummy_audio = np.zeros(16000, dtype=np.float32)  # 1秒の無音
    try:
        segments, _ = model.transcribe(
            dummy_audio,
            language=config.language,
            beam_size=1,
        )
        # セグメントをイテレート (遅延評価なので実行を強制)
        list(segments)
    except Exception as e:
        logger.warning(f"Warm-up failed: {e}")
    logger.info("Model warm-up complete")
