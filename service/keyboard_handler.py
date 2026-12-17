import logging
import tkinter as tk
from typing import Callable, Dict, List, Optional, Tuple

from pynput import keyboard as pynput_keyboard

from utils.app_config import AppConfig


def _to_pynput_hotkey(key_str: str) -> str:
    """設定値の表記をpynput形式に変換"""
    parts = [p.strip().lower() for p in key_str.split("+") if p.strip()]
    return "+".join(p if len(p) == 1 else f"<{p}>" for p in parts)


class KeyboardHandler:
    def __init__(
            self,
            master: tk.Tk,
            config: AppConfig,
            toggle_recording_callback: Callable[[], None],
            toggle_punctuation_callback: Callable[[], None],
            reload_audio_callback: Callable[[], None],
            close_application_callback: Callable[[], None],
            edit_selection_callback: Callable[[], None],
    ):
        self.master = master
        self.config = config
        self._toggle_recording = toggle_recording_callback
        self._edit_selection = edit_selection_callback
        self._toggle_punctuation = toggle_punctuation_callback
        self._reload_audio = reload_audio_callback
        self._close_application = close_application_callback
        self._listener: Optional[pynput_keyboard.GlobalHotKeys] = None
        self.setup_keyboard_listeners()

    def setup_keyboard_listeners(self) -> None:
        bindings: List[Tuple[str, Callable[[], None]]] = [
            (self.config.toggle_recording_key, self._toggle_recording),
            (self.config.exit_app_key, self._close_application),
            (self.config.toggle_punctuation_key, self._toggle_punctuation),
            (self.config.reload_audio_key, self._reload_audio),
            (self.config.edit_selection_key, self._edit_selection),
        ]
        hotkeys: Dict[str, Callable[[], None]] = {}
        for key, callback in bindings:
            if not key:
                continue
            try:
                hotkeys[_to_pynput_hotkey(key)] = self._schedule(callback)
            except Exception as e:
                logging.error(f"キーバインド変換エラー ({key}): {e}")

        if not hotkeys:
            return

        try:
            self._listener = pynput_keyboard.GlobalHotKeys(hotkeys)
            self._listener.daemon = True
            self._listener.start()
        except Exception as e:
            logging.error(f"キーボードリスナーの起動に失敗しました: {e}")

    def _schedule(self, callback: Callable[[], None]) -> Callable[[], None]:
        """pynput のスレッドから Tk のメインスレッドへ処理を渡すハンドラを返す"""
        def handler() -> None:
            try:
                self.master.after(0, callback)
            except Exception as e:
                logging.error(f"ホットキー処理中にエラー: {e}")
        return handler

    def cleanup(self) -> None:
        try:
            if self._listener is not None:
                self._listener.stop()
                self._listener = None
        except Exception as e:
            logging.error(f"キーボードリスナーの解放中にエラーが発生しました: {e}")
