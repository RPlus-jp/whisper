# -*- coding: utf-8 -*-
"""
設定ファイル
アプリケーション全体の設定を管理します。
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class AudioConfig:
    """音声入力設定"""
    # サンプリングレート (Whisperは16kHzを要求)
    sample_rate: int = 16000

    # チャンネル数 (モノラル)
    channels: int = 1

    # フレームサイズ (Silero VADは最低32ms必要)
    # 16kHz × 32ms = 512サンプル
    frame_duration_ms: int = 32

    # PyAudioのバッファサイズ (Silero VAD要件: 512以上)
    chunk_size: int = 512

    # 入力デバイスインデックス (Noneでデフォルトデバイス)
    device_index: Optional[int] = None


@dataclass
class VADConfig:
    """音声活動検出 (VAD) 設定 - Silero VAD"""
    # 発話終了とみなす無音時間 (ミリ秒)
    silence_duration_ms: int = 500

    # 最小発話時間 (これより短い音声は破棄)
    min_speech_duration_ms: int = 200

    # 発話開始と判定するための連続音声フレーム数
    speech_start_frames: int = 3

    # 発話終了と判定するための連続無音フレーム数
    @property
    def silence_frames(self) -> int:
        return self.silence_duration_ms // 32  # 32msフレーム想定


@dataclass
class WhisperConfig:
    """Whisper推論設定"""
    # モデル名 (large-v3-turbo推奨、VRAMが厳しければmedium)
    model_name: str = "large-v3-turbo"

    # デバイス
    device: str = "cuda"

    # 量子化タイプ (int8でVRAM節約)
    compute_type: str = "int8"

    # 推論言語 (日本語固定)
    language: str = "ja"

    # ビームサイズ (低いほど高速、精度とトレードオフ)
    beam_size: int = 3

    # 初期プロンプト (句読点制御用)
    initial_prompt: str = "こんにちは。今日は良い天気ですね。"

    # VAD フィルター (Whisper内蔵VAD)
    vad_filter: bool = True

    # 幻覚フィルタ用のブラックリスト
    hallucination_filters: tuple = (
        "ご視聴ありがとうございました",
        "ありがとうございました",
        "チャンネル登録",
        "高評価",
        "お願いします",
        "ご覧いただき",
        "字幕",
        "...",
        "♪",
        "MBS",
        "MUSIC",
    )


@dataclass
class HotkeyConfig:
    """ホットキー設定"""
    # プッシュ・トゥ・トーク用キー (右Ctrlを押している間録音)
    push_to_talk_key: str = "right ctrl"

    # アプリケーション終了キー
    quit_key: str = "ctrl+shift+q"

    # トグルモード (Trueならキーを押すたびにオン/オフ切替)
    toggle_mode: bool = False


@dataclass
class AppConfig:
    """アプリケーション全体設定"""
    audio: AudioConfig
    vad: VADConfig
    whisper: WhisperConfig
    hotkey: HotkeyConfig

    # デバッグモード
    debug: bool = False

    # ログレベル
    log_level: str = "INFO"


def get_default_config() -> AppConfig:
    """デフォルト設定を取得"""
    return AppConfig(
        audio=AudioConfig(),
        vad=VADConfig(),
        whisper=WhisperConfig(),
        hotkey=HotkeyConfig(),
        debug=False,
        log_level="INFO",
    )
