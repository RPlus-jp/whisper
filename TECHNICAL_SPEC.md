# Whisper音声入力アプリケーション - 技術仕様書

## 1. 概要

| 項目 | 内容 |
|------|------|
| **アプリ名** | Whisper Voice Input App |
| **目的** | 音声をリアルタイムでテキストに変換し、アクティブウィンドウに入力 |
| **プラットフォーム** | Windows |
| **言語** | Python |

---

## 2. アーキテクチャ

```
┌─────────────────────────────────────────────────────────────┐
│                         main.py                              │
│                    (エントリーポイント)                       │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│                         app.py                               │
│            (メインアプリ・システムトレイ・ホットキー)          │
└──┬───────────────────────┬───────────────────────┬──────────┘
   │                       │                       │
┌──▼───────────┐   ┌───────▼───────┐   ┌─────────▼─────────┐
│ audio_recorder│   │  transcriber  │   │   text_input      │
│   .py         │   │     .py       │   │      .py          │
│(マイク入力)   │   │(Whisper推論)  │   │(テキスト入力)     │
└──────┬───────┘   └───────▲───────┘   └─────────▲─────────┘
       │                   │                     │
┌──────▼───────┐           │                     │
│   vad.py     │           │                     │
│(Silero VAD)  │     [audio_queue]         [text_queue]
└──────────────┘           │                     │
                           └─────────────────────┘
```

---

## 3. モジュール構成

### 3.1 main.py
- **役割**: エントリーポイント、コマンドライン引数解析
- **コマンドライン引数**:

| 引数 | デフォルト | 説明 |
|------|-----------|------|
| `--model` | `large-v3-turbo` | Whisperモデル名 |
| `--device` | `cuda` | 推論デバイス (cuda/cpu) |
| `--compute-type` | `int8` | 量子化タイプ |
| `--hotkey` | `right ctrl` | 録音用ホットキー |
| `--toggle` | `false` | トグルモード |
| `--silence-ms` | `500` | 無音判定時間 (ms) |
| `--min-speech-ms` | `200` | 最小発話時間 (ms) |
| `--beam-size` | `3` | ビームサイズ |
| `--audio-device` | `None` | 音声デバイスインデックス |
| `--debug` | `false` | デバッグモード |

### 3.2 config.py
- **役割**: 設定データクラスの定義

| クラス | 内容 |
|--------|------|
| `AudioConfig` | サンプリングレート(16kHz)、チャンネル(1)、チャンクサイズ(512) |
| `VADConfig` | 無音判定時間、最小発話時間、発話開始フレーム数 |
| `WhisperConfig` | モデル名、デバイス、言語(ja)、幻覚フィルタ |
| `HotkeyConfig` | 録音キー、終了キー、トグルモード |
| `AppConfig` | 上記の統合設定 |

### 3.3 app.py (WhisperApp)
- **役割**: メインアプリケーション、コンポーネント統合
- **機能**:
  - システムトレイアイコン (pystray)
  - ホットキー制御 (keyboard)
  - 録音中オーバーレイ表示 (Tkinter別プロセス)
  - オーディオデバイス切替
  - ダブルタップで録音ON/OFF

### 3.4 audio_recorder.py (AudioRecorder)
- **役割**: マイク入力の管理
- **ライブラリ**: PyAudio
- **設定**: 16kHz、モノラル、16bit PCM
- **動作**: 別スレッドで常時録音、アクティブ時のみVADに転送

### 3.5 vad.py (VoiceActivityDetector)
- **役割**: 音声活動検出
- **ライブラリ**: Silero VAD (PyTorch)
- **閾値**: 0.3 (発話確率)
- **バッファ**: プリスピーチバッファ(10フレーム)保持
- **機能**: 発話開始/終了検出、最小発話時間フィルタ

### 3.6 transcriber.py (Transcriber)
- **役割**: 音声→テキスト変換
- **ライブラリ**: Faster-Whisper (CTranslate2)
- **機能**:
  - 別スレッドで推論実行
  - 幻覚フィルタリング（「ご視聴ありがとうございました」等）
  - モデルウォームアップ

### 3.7 text_input.py (TextInputHandler)
- **役割**: テキストをアクティブウィンドウに入力
- **方式**: クリップボード経由 (Ctrl+V)
- **機能**:
  - IME自動制御（一時オフ→復元）
  - コンソール判定 (Ctrl+Shift+V対応)
  - Windows API直接使用 (SendInput)

---

## 4. 依存ライブラリ

```
# Core
faster-whisper>=1.0.0    # Whisper推論 (CTranslate2ベース)
torch>=2.5.1+cu121       # PyTorch (CUDA 12.x)
torchaudio>=2.5.1+cu121  # 音声処理

# Audio
PyAudio>=0.2.13          # マイク入力

# Input/Output
pyperclip>=1.8.2         # クリップボード操作
pyautogui>=0.9.54        # キーボード入力シミュレーション
keyboard>=0.13.5         # グローバルホットキー
pystray                  # システムトレイ
Pillow                   # アイコン画像処理

# Other
numpy>=1.24.0            # 数値計算
```

---

## 5. 音声処理パイプライン

```
マイク入力 (PyAudio)
    │
    ▼ 16kHz, Mono, 16bit PCM, 512 samples/frame
    │
Silero VAD (vad.py)
    │ ・発話確率 > 0.3 で発話検出
    │ ・連続3フレームで発話開始
    │ ・500ms無音で発話終了
    ▼
audio_queue (bytes)
    │
    ▼
Faster-Whisper (transcriber.py)
    │ ・モデル: large-v3-turbo
    │ ・量子化: int8
    │ ・言語: ja (日本語固定)
    │ ・幻覚フィルタ適用
    ▼
text_queue (str)
    │
    ▼
TextInputHandler (text_input.py)
    │ ・クリップボードにコピー
    │ ・IMEオフ → Ctrl+V → IME復元
    ▼
アクティブウィンドウに入力
```

---

## 6. ホットキー

| キー | 動作 |
|------|------|
| `Right Ctrl` x2 (ダブルタップ) | 録音ON/OFF切替 |
| `Ctrl+Shift+Q` | アプリケーション終了 |

---

## 7. UI機能

- **システムトレイ**: アイコン表示、録音状態インジケータ
- **トレイメニュー**: デバイス切替、ホットキー表示、終了
- **録音オーバーレイ**: 画面右上に赤い丸を表示

---

## 8. ファイル構成

```
F:\projects\whisper\
├── main.py              # エントリーポイント
├── app.py               # メインアプリケーション
├── audio_recorder.py    # マイク入力
├── vad.py               # 音声活動検出
├── transcriber.py       # Whisper推論
├── text_input.py        # テキスト入力
├── config.py            # 設定定義
├── settings.py          # ユーザー設定管理
├── settings.json        # 保存された設定
├── requirements.txt     # 依存パッケージ
├── modern_glow_icon.ico # トレイアイコン
└── venv/                # Python仮想環境
```

---

## 9. 動作要件

- **OS**: Windows 10/11
- **GPU**: CUDA 12.x対応NVIDIA GPU (推奨)
- **VRAM**: 4GB以上 (large-v3-turboモデル使用時)
- **Python**: 3.10以上

---

## 10. 設定ファイル

### settings.json
ユーザー設定を永続化するJSONファイル。

```json
{
  "audio_device_index": 1
}
```

---

## 11. 幻覚フィルタ

Whisperモデルが無音時に生成しがちな誤認識をフィルタリング:

- 「ご視聴ありがとうございました」
- 「ありがとうございました」
- 「チャンネル登録」
- 「高評価」
- 「お願いします」
- 「ご覧いただき」
- 「字幕」
- 「...」
- 「♪」
- 「MBS」
- 「MUSIC」

また、同じ文字の繰り返し（例: 「あああああ」）もフィルタリング。

---

## 12. スレッド構成

| スレッド | 役割 |
|----------|------|
| メインスレッド | システムトレイ実行 (pystray.Icon.run) |
| 録音スレッド | PyAudioからの音声読み取り、VAD処理 |
| 推論スレッド | Whisperモデルによる音声認識 |
| 入力スレッド | テキストのクリップボード経由入力 |

スレッド間通信には `queue.Queue` を使用。
