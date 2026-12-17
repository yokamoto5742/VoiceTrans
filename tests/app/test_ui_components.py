import os
import tkinter as tk
from unittest.mock import Mock, patch

from app.ui_components import UIComponents
from tests.conftest import dict_to_app_config


def _make_components(temp_dir: str) -> tuple[UIComponents, Mock, Mock]:
    master = Mock(spec=tk.Tk)
    load_audio_file = Mock()
    config = dict_to_app_config({'PATHS': {'TEMP_DIR': temp_dir}})
    with patch('app.ui_components.tk.StringVar'):
        components = UIComponents(
            master,
            config,
            toggle_recording=Mock(),
            toggle_punctuation=Mock(),
            change_mode=Mock(),
            reload_replacements=Mock(),
            load_audio_file=load_audio_file,
        )
    return components, master, load_audio_file


class TestUIComponentsLoadAudioFile:
    """音声ファイルの読み込みを load_audio_file に渡すテストクラス"""

    def test_reload_latest_audio_passes_newest_file(self, tmp_path):
        """正常系: 最新の音声ファイルのパスを直接渡し、クリップボードを使わない"""
        old_file = tmp_path / 'old.wav'
        new_file = tmp_path / 'new.wav'
        old_file.write_bytes(b'')
        new_file.write_bytes(b'')
        os.utime(old_file, (1, 1))
        components, master, load_audio_file = _make_components(str(tmp_path))

        components.reload_latest_audio()

        load_audio_file.assert_called_once_with(str(new_file))
        master.clipboard_clear.assert_not_called()
        master.clipboard_append.assert_not_called()

    @patch('app.ui_components.messagebox.showwarning')
    def test_reload_latest_audio_warns_without_files(self, mock_warning, tmp_path):
        """異常系: 音声ファイルがなければ警告し、読み込まない"""
        components, _, load_audio_file = _make_components(str(tmp_path))

        components.reload_latest_audio()

        mock_warning.assert_called_once()
        load_audio_file.assert_not_called()

    @patch('app.ui_components.filedialog.askopenfilename', return_value='C:/audio/test.wav')
    def test_open_audio_file_passes_selected_path(self, _mock_dialog, tmp_path):
        """正常系: 選択したファイルのパスを直接渡す"""
        components, master, load_audio_file = _make_components(str(tmp_path))

        components.open_audio_file()

        load_audio_file.assert_called_once_with('C:/audio/test.wav')
        master.clipboard_append.assert_not_called()

    @patch('app.ui_components.filedialog.askopenfilename', return_value='')
    def test_open_audio_file_cancelled(self, _mock_dialog, tmp_path):
        """正常系: ダイアログをキャンセルしたら何もしない"""
        components, _, load_audio_file = _make_components(str(tmp_path))

        components.open_audio_file()

        load_audio_file.assert_not_called()
