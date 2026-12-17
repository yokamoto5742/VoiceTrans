# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 概要

Windows 専用の tkinter デスクトップアプリ。グローバルホットキー (pynput) で録音し、Gemini で文字起こしして、クリップボード経由の Ctrl+V でアクティブウィンドウに貼り付ける。

## コマンド

- 起動: `uv run python main.py`
- exe ビルド: `uv run python build.py` (PyInstaller。`.spec` はコミットしない)
- 型チェック: `uv run pyright` (設定は `pyproject.toml` の `[tool.pyright]`)

## 注意点

- バージョンを上げるときは `pyproject.toml`・`app/__init__.py` の `__version__`・`docs/CHANGELOG.md` をそろえ、`uv lock` で `uv.lock` も更新する。
- `GEMINI_API_KEY` は `utils/env_loader.py` が `%APPDATA%\VoiceTrans\.env` から読む (`os.environ` ではない)。
- `utils/config.ini` や `data/` のファイルを追加・移動したら、`build.py` の `--add-data` と `utils/app_config.py`・`utils/config_manager.py` の `sys._MEIPASS` によるパス解決も合わせて直す。
- tkinter はスレッドセーフでないため、別スレッドからの UI 更新は `UIQueueProcessor` か `after()` を経由する。
