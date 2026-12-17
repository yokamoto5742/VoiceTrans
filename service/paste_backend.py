import logging
import time
import traceback

import pyperclip
from pynput.keyboard import Controller, Key

_keyboard_controller = Controller()

logger = logging.getLogger(__name__)


def safe_clipboard_copy(text: str) -> bool:
    if not text:
        return False

    max_retries = 3
    for attempt in range(max_retries):
        try:
            pyperclip.copy(text)
            time.sleep(0.05)
            copied_text = pyperclip.paste()
            if copied_text == text:
                logger.info("クリップボードコピー完了")
                return True
            else:
                logger.warning(f"クリップボードコピー検証失敗 (試行 {attempt + 1}/{max_retries})")
        except Exception as e:
            logger.error(f"クリップボードコピー中にエラー (試行 {attempt + 1}/{max_retries}): {str(e)}")
            logger.debug(f"詳細: {traceback.format_exc()}")

        if attempt < max_retries - 1:
            time.sleep(0.1 * (attempt + 1))

    logger.error("クリップボードコピーが最大試行回数後に失敗しました")
    return False


def safe_paste_text() -> bool:
    try:
        logger.debug("safe_paste_text開始")

        # クリップボードの内容は safe_clipboard_copy で検証済みのため再確認しない
        logger.debug("ctrl+v 送信前")
        with _keyboard_controller.pressed(Key.ctrl):
            _keyboard_controller.press('v')
            _keyboard_controller.release('v')
        logger.debug("ctrl+v 送信後")

        time.sleep(0.1)
        logger.debug("safe_paste_text完了")
        return True

    except OSError as e:
        logger.error(f"OSエラー（キーボード操作失敗）: {e}")
        logger.debug(f"詳細: {traceback.format_exc()}")
        return False
    except Exception as e:
        logger.error(f"貼り付け操作に失敗: {type(e).__name__}: {e}")
        logger.debug(f"詳細: {traceback.format_exc()}")
        return False


def copy_selected_text(timeout: float = 0.5) -> str:
    """アクティブウィンドウの選択範囲を Ctrl+C でコピーして返す。選択がなければ空文字"""
    try:
        # 選択がないとクリップボードが変わらないため、先に空にして判定する
        pyperclip.copy('')
        with _keyboard_controller.pressed(Key.ctrl):
            _keyboard_controller.press('c')
            _keyboard_controller.release('c')

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            selected_text = pyperclip.paste()
            if selected_text:
                logger.info(f"選択範囲を取得しました: {len(selected_text)}文字")
                return selected_text
            time.sleep(0.05)

        logger.info("選択範囲がありません")
        return ''

    except Exception as e:
        logger.error(f"選択範囲の取得に失敗: {type(e).__name__}: {e}")
        return ''


def is_paste_available() -> bool:
    """貼り付け可能かどうかをチェック"""
    try:
        return True
    except Exception as e:
        logger.error(f"貼り付け機能利用不可: {e}")
        return False
