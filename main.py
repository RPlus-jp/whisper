# -*- coding: utf-8 -*-
"""
Whisper音声入力アプリケーション - エントリーポイント

使用方法:
    python main.py [オプション]

オプション:
    --model MODEL       Whisperモデル名 (default: large-v3-turbo)
    --device DEVICE     デバイス: cuda または cpu (default: cuda)
    --hotkey KEY        録音用ホットキー (default: f2)
    --toggle            トグルモード (押すたびにオン/オフ切替)
    --list-devices      音声入力デバイス一覧を表示
    --debug             デバッグモード
"""

import argparse
import sys
import os

# pythonw.exe で実行時はログファイルに出力
def setup_logging_for_pythonw():
    """pythonw.exe実行時のログ設定"""
    if sys.executable.endswith('pythonw.exe'):
        log_dir = os.path.dirname(os.path.abspath(__file__))
        log_file = os.path.join(log_dir, 'whisper_error.log')
        sys.stdout = open(log_file, 'w', encoding='utf-8')
        sys.stderr = sys.stdout

setup_logging_for_pythonw()

from config import (
    AppConfig,
    AudioConfig,
    VADConfig,
    WhisperConfig,
    HotkeyConfig,
)
from audio_recorder import list_audio_devices
from app import WhisperApp
from settings import get_default_audio_device


def parse_args():
    """コマンドライン引数を解析"""
    parser = argparse.ArgumentParser(
        description="Whisper音声入力アプリケーション",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--model",
        type=str,
        default="large-v3-turbo",
        help="Whisperモデル名 (large-v3-turbo, medium, small, base, tiny)",
    )

    parser.add_argument(
        "--device",
        type=str,
        default="cuda",
        choices=["cuda", "cpu"],
        help="推論デバイス",
    )

    parser.add_argument(
        "--compute-type",
        type=str,
        default="int8",
        choices=["int8", "int8_float16", "float16", "float32"],
        help="量子化タイプ (int8推奨)",
    )

    parser.add_argument(
        "--hotkey",
        type=str,
        default="right ctrl",
        help="録音用ホットキー (right ctrl, f2, など)",
    )

    parser.add_argument(
        "--toggle",
        action="store_true",
        help="トグルモード (押すたびにオン/オフ切替)",
    )

    parser.add_argument(
        "--silence-ms",
        type=int,
        default=500,
        help="発話終了とみなす無音時間 (ミリ秒)",
    )

    parser.add_argument(
        "--min-speech-ms",
        type=int,
        default=200,
        help="最小発話時間 (ミリ秒、これより短いと破棄)",
    )

    parser.add_argument(
        "--beam-size",
        type=int,
        default=3,
        help="ビームサイズ (低いほど高速)",
    )

    parser.add_argument(
        "--audio-device",
        type=int,
        default=None,
        help="音声入力デバイスのインデックス",
    )

    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="音声入力デバイス一覧を表示して終了",
    )

    parser.add_argument(
        "--debug",
        action="store_true",
        help="デバッグモード",
    )

    return parser.parse_args()


def main():
    """メイン関数"""
    args = parse_args()

    # デバイス一覧表示
    if args.list_devices:
        list_audio_devices()
        return 0

    # デバイス設定 (コマンドライン > 保存済み設定 > デフォルト)
    audio_device = args.audio_device
    if audio_device is None:
        audio_device = get_default_audio_device()

    # 設定を構築
    config = AppConfig(
        audio=AudioConfig(
            device_index=audio_device,
        ),
        vad=VADConfig(
            silence_duration_ms=args.silence_ms,
            min_speech_duration_ms=args.min_speech_ms,
        ),
        whisper=WhisperConfig(
            model_name=args.model,
            device=args.device,
            compute_type=args.compute_type,
            beam_size=args.beam_size,
        ),
        hotkey=HotkeyConfig(
            push_to_talk_key=args.hotkey,
            toggle_mode=args.toggle,
        ),
        debug=args.debug,
        log_level="DEBUG" if args.debug else "INFO",
    )

    # アプリケーション実行
    app = WhisperApp(config)
    app.run()

    return 0


if __name__ == "__main__":
    sys.exit(main())
