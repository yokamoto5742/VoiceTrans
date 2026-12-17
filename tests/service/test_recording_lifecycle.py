import tkinter as tk
from unittest.mock import Mock, patch

import pytest

from service.audio_file_manager import AudioFileManager
from service.audio_recorder import AudioRecorder
from service.clipboard_manager import ClipboardManager
from service.recording_lifecycle import RecordingLifecycle
from service.transcription_handler import TranscriptionHandler
from app.ui_queue_processor import UIQueueProcessor
from tests.conftest import dict_to_app_config


def _make_lifecycle(config_dict: dict | None = None):
    if config_dict is None:
        config_dict = {
            'KEYS': {'TOGGLE_RECORDING': 'Pause'},
            'RECORDING': {'AUTO_STOP_TIMER': '60'},
            'PATHS': {'TEMP_DIR': '/test/temp'},
            'FORMATTING': {'USE_PUNCTUATION': 'True'}
        }
    config = dict_to_app_config(config_dict)
    master = Mock(spec=tk.Tk)
    master.winfo_exists.return_value = True

    recorder = Mock(spec=AudioRecorder)
    recorder.is_recording = False

    audio_file_manager = Mock(spec=AudioFileManager)
    transcription_handler = Mock(spec=TranscriptionHandler)
    transcription_handler.is_processing.return_value = False
    transcription_handler.use_punctuation = True

    clipboard_manager = Mock(spec=ClipboardManager)
    ui_processor = Mock(spec=UIQueueProcessor)
    ui_processor.is_ui_valid.return_value = True
    ui_processor.is_shutting_down = False

    notification_callback = Mock()

    with patch('service.recording_lifecycle.RecordingTimer') as mock_timer_class:
        mock_timer = Mock()
        mock_timer_class.return_value = mock_timer

        lifecycle = RecordingLifecycle(
            master, config, recorder, audio_file_manager,
            transcription_handler, clipboard_manager,
            ui_processor, notification_callback
        )
        lifecycle.recording_timer = mock_timer

    return lifecycle, master, recorder, audio_file_manager, transcription_handler, clipboard_manager, ui_processor


def _wire_callbacks(lifecycle: RecordingLifecycle):
    update_record_button = Mock()
    update_status_label = Mock()
    lifecycle.wire_ui_callbacks(update_record_button, update_status_label)
    update_status_label.reset_mock()
    return update_record_button, update_status_label


class TestRecordingLifecycleInit:
    """RecordingLifecycle初期化のテストクラス"""

    def test_init_success(self):
        """正常系: 正常初期化"""
        lifecycle, master, recorder, afm, th, cm, ui = _make_lifecycle()

        assert lifecycle.master == master
        assert lifecycle.recorder == recorder
        assert lifecycle.audio_file_manager == afm
        assert lifecycle.transcription_handler == th
        assert lifecycle.clipboard_manager == cm
        assert lifecycle.ui_processor == ui

        afm.cleanup_temp_files.assert_called_once()

    def test_wire_ui_callbacks(self):
        """正常系: UIコールバックを接続し、ステータスを待機中の表示にする"""
        lifecycle, *_ = _make_lifecycle()
        update_btn = Mock()
        update_label = Mock()

        lifecycle.wire_ui_callbacks(update_btn, update_label)

        assert lifecycle._update_record_button == update_btn
        assert lifecycle._update_status_label == update_label
        update_label.assert_called_once_with('Pauseキーで音声入力開始/停止')

    def test_callbacks_before_wiring_do_nothing(self):
        """正常系: UI接続前に呼ばれても例外にならない"""
        lifecycle, *_ = _make_lifecycle()

        lifecycle._reset_status()
        lifecycle._update_record_button(True)


class TestRecordingLifecycleHandleError:
    """_handle_error()のテストクラス"""

    def setup_method(self):
        (self.lifecycle, _, self.recorder, _, _, _, self.ui) = _make_lifecycle()
        self.update_btn, self.update_label = _wire_callbacks(self.lifecycle)

    def test_handle_error_notifies_and_resets(self):
        """正常系: 録音を止め、通知してUIを待機状態に戻す"""
        self.recorder.is_recording = True

        self.lifecycle._handle_error('エラー内容')

        self.recorder.stop_recording.assert_called_once()
        self.lifecycle.show_notification.assert_called_once_with('エラー', 'エラー内容')  # type: ignore[attr-defined]
        self.update_label.assert_called_once_with('Pauseキーで音声入力開始/停止')
        self.update_btn.assert_called_once_with(False)

    def test_handle_error_skips_ui_when_invalid(self):
        """異常系: UIが無効ならログだけ出す"""
        self.ui.is_ui_valid.return_value = False

        self.lifecycle._handle_error('エラー内容')

        self.lifecycle.show_notification.assert_not_called()  # type: ignore[attr-defined]
        self.update_btn.assert_not_called()


class TestRecordingLifecycleToggleRecording:
    """toggle_recording()のテストクラス"""

    def setup_method(self):
        self.lifecycle, self.master, self.recorder, *_ = _make_lifecycle()
        _wire_callbacks(self.lifecycle)

    def test_toggle_when_not_recording_starts(self):
        """正常系: 録音中でない場合は開始"""
        self.recorder.is_recording = False

        with patch.object(self.lifecycle, 'start_recording') as mock_start:
            self.lifecycle.toggle_recording()
            mock_start.assert_called_once()

    def test_toggle_when_recording_stops(self):
        """正常系: 録音中の場合は停止"""
        self.recorder.is_recording = True

        with patch.object(self.lifecycle, 'stop_recording') as mock_stop:
            self.lifecycle.toggle_recording()
            mock_stop.assert_called_once()

    def test_toggle_runtime_error_is_swallowed(self):
        """異常系: start_recordingでRuntimeErrorが発生しても例外は上がらない"""
        self.recorder.is_recording = False

        with patch.object(self.lifecycle, 'start_recording', side_effect=RuntimeError("already running")):
            self.lifecycle.toggle_recording()  # 例外なし


class TestRecordingLifecycleStartRecording:
    """start_recording()のテストクラス"""

    def setup_method(self):
        self.lifecycle, self.master, self.recorder, _, self.th, *_ = _make_lifecycle()
        self.update_btn, self.update_label = _wire_callbacks(self.lifecycle)

    @patch('service.recording_lifecycle.threading.Thread')
    def test_start_recording_success(self, mock_thread_class):
        """正常系: 録音開始成功"""
        mock_thread = Mock()
        mock_thread_class.return_value = mock_thread

        self.lifecycle.start_recording()

        self.th.reset_cancel.assert_called_once()
        self.recorder.start_recording.assert_called_once()
        self.update_btn.assert_called_once_with(True)
        self.update_label.assert_called_once()
        mock_thread.start.assert_called_once()
        self.lifecycle.recording_timer.start.assert_called()  # type: ignore[attr-defined]

    def test_start_recording_raises_if_thread_alive(self):
        """異常系: 処理スレッドが実行中の場合はRuntimeError"""
        self.th.is_processing.return_value = True

        with pytest.raises(RuntimeError, match="前回の処理が完了していません"):
            self.lifecycle.start_recording()


class TestRecordingLifecycleStopRecording:
    """stop_recording()のテストクラス"""

    def setup_method(self):
        self.lifecycle, self.master, self.recorder, _, self.th, *_ = _make_lifecycle()
        self.update_btn, self.update_label = _wire_callbacks(self.lifecycle)

    def test_stop_recording_success(self):
        """正常系: 録音停止成功"""
        with patch.object(self.lifecycle, '_stop_recording_process') as mock_process:
            self.lifecycle.stop_recording()
            self.lifecycle.recording_timer.cancel.assert_called()  # type: ignore[attr-defined]
            mock_process.assert_called_once()

    def test_stop_recording_process(self):
        """正常系: 録音停止処理の詳細"""
        test_frames = [b'frame1', b'frame2']
        self.recorder.stop_recording.return_value = (test_frames, 16000)
        self.th.is_processing.return_value = True

        self.lifecycle._stop_recording_process()

        self.recorder.stop_recording.assert_called_once()
        self.update_btn.assert_called_once_with(False)
        self.update_label.assert_called_once_with("テキスト出力中...")
        self.th.start_transcription.assert_called_once_with(
            test_frames, 16000, self.lifecycle._safe_ui_update, self.lifecycle._handle_error, None
        )
        self.master.after.assert_called_once_with(100, self.lifecycle._watch_processing)

    def test_watch_processing_resets_status_when_done(self):
        """正常系: 処理が終わったらステータスを待機中に戻す"""
        self.th.is_processing.return_value = False

        self.lifecycle._watch_processing()

        self.update_label.assert_called_once_with('Pauseキーで音声入力開始/停止')
        self.master.after.assert_not_called()

    def test_stop_recording_recorder_error(self):
        """異常系: 録音停止時のエラー"""
        self.recorder.stop_recording.side_effect = Exception("recorder error")

        with patch.object(self.lifecycle, '_handle_error') as mock_handler:
            self.lifecycle._stop_recording_process()
            mock_handler.assert_called_once()


class TestRecordingLifecycleEditRecording:
    """toggle_edit_recording()のテストクラス"""

    def setup_method(self):
        (self.lifecycle, self.master, self.recorder, _, self.th,
         self.clipboard_manager, _) = _make_lifecycle()
        self.update_btn, self.update_label = _wire_callbacks(self.lifecycle)
        self.recorder.stop_recording.return_value = ([b'frame'], 16000)

    def _passed_source_text(self):
        return self.th.start_transcription.call_args.args[4]

    def test_edit_recording_passes_selected_text(self):
        """正常系: 録音中に取得した選択範囲を文字起こしに渡す"""
        self.clipboard_manager.capture_selection.return_value = '元の文章'

        with patch.object(self.lifecycle, '_safe_record'):
            self.lifecycle.toggle_edit_recording()
        self.recorder.is_recording = True
        self.lifecycle.toggle_edit_recording()

        self.recorder.start_recording.assert_called_once()
        self.update_label.assert_any_call('音声編集中... (scroll_lockキーで停止)')
        assert self._passed_source_text() == '元の文章'

    def test_normal_recording_after_edit_passes_none(self):
        """正常系: 通常の録音では選択範囲を取得せずNoneを渡す"""
        with patch.object(self.lifecycle, '_safe_record'):
            self.lifecycle.toggle_edit_recording()
            self.recorder.is_recording = True
            self.lifecycle.stop_recording()
            self.recorder.is_recording = False
            self.clipboard_manager.capture_selection.reset_mock()
            self.th.start_transcription.reset_mock()
            self.lifecycle.toggle_recording()
        self.recorder.is_recording = True
        self.lifecycle.toggle_recording()

        self.clipboard_manager.capture_selection.assert_not_called()
        assert self._passed_source_text() is None

    def test_edit_recording_skips_when_processing(self):
        """異常系: 前回の処理中は録音も選択範囲の取得もしない"""
        self.th.is_processing.return_value = True

        self.lifecycle.toggle_edit_recording()

        self.recorder.start_recording.assert_not_called()
        self.clipboard_manager.capture_selection.assert_not_called()


class TestRecordingLifecycleUsePunctuation:
    """use_punctuationプロパティのテストクラス"""

    def test_use_punctuation_getter(self):
        """正常系: getterが正常に動作"""
        lifecycle, *_ = _make_lifecycle()
        assert lifecycle.use_punctuation is True

    def test_use_punctuation_setter(self):
        """正常系: setterがTranscriptionHandlerも更新"""
        lifecycle, _, _, _, th, *_ = _make_lifecycle()

        lifecycle.use_punctuation = False

        assert lifecycle.use_punctuation is False
        assert th.use_punctuation is False


class TestRecordingLifecycleHandleAudioFile:
    """handle_audio_file()のテストクラス"""

    def setup_method(self):
        (self.lifecycle, self.master, self.recorder, _, self.th, _, _) = _make_lifecycle()
        self.update_btn, self.update_label = _wire_callbacks(self.lifecycle)
        self.master.clipboard_get.return_value = '/test/audio.wav'

    @patch('service.recording_lifecycle.os.path.exists', return_value=True)
    def test_starts_file_transcription_in_thread(self, _mock_exists):
        """正常系: 音声ファイルの文字起こしを処理スレッドで開始し、完了を監視する"""
        self.th.is_processing.side_effect = [False, True]

        self.lifecycle.handle_audio_file(None)

        self.update_label.assert_called_once_with('音声ファイル処理中...')
        self.th.start_file_transcription.assert_called_once_with(
            '/test/audio.wav', self.lifecycle._safe_ui_update, self.lifecycle._handle_error
        )
        self.master.after.assert_called_once_with(100, self.lifecycle._watch_processing)

    @patch('service.recording_lifecycle.os.path.exists', return_value=False)
    def test_missing_file_notifies(self, _mock_exists):
        """異常系: ファイルがなければ通知して処理しない"""
        self.lifecycle.handle_audio_file(None)

        self.lifecycle.show_notification.assert_called_once_with(  # type: ignore[attr-defined]
            'エラー', '音声ファイルが見つかりません'
        )
        self.th.start_file_transcription.assert_not_called()

    def test_skips_while_processing(self):
        """異常系: 前回の処理中は開始しない"""
        self.th.is_processing.return_value = True

        self.lifecycle.handle_audio_file(None)

        self.th.start_file_transcription.assert_not_called()

    def test_skips_while_recording(self):
        """異常系: 録音中は開始しない"""
        self.recorder.is_recording = True

        self.lifecycle.handle_audio_file(None)

        self.th.start_file_transcription.assert_not_called()


class TestRecordingLifecycleSafeUiUpdate:
    """_safe_ui_update()のテストクラス"""

    def test_safe_ui_update_calls_clipboard(self):
        """正常系: ClipboardManager.copy_and_pasteを呼ぶ"""
        lifecycle, _, _, _, _, cm, ui = _make_lifecycle()
        ui.is_ui_valid.return_value = True

        lifecycle._safe_ui_update("テキスト")

        cm.copy_and_paste.assert_called_once_with("テキスト")

    def test_safe_ui_update_skips_when_ui_invalid(self):
        """異常系: UI無効時はスキップ"""
        lifecycle, _, _, _, _, cm, ui = _make_lifecycle()
        ui.is_ui_valid.return_value = False

        lifecycle._safe_ui_update("テキスト")

        cm.copy_and_paste.assert_not_called()


class TestRecordingLifecycleCleanup:
    """cleanup()のテストクラス"""

    def test_cleanup_success(self):
        """正常系: クリーンアップ成功"""
        lifecycle, _, recorder, _afm, th, _, ui = _make_lifecycle()
        _wire_callbacks(lifecycle)
        recorder.is_recording = False

        lifecycle.cleanup()

        ui.shutdown.assert_called_once()
        th.cancel.assert_called_once()
        lifecycle.recording_timer.cleanup.assert_called()  # type: ignore[attr-defined]
        _afm.cleanup_temp_files.assert_called()

    def test_cleanup_stops_active_recording(self):
        """正常系: 録音中の場合は停止する"""
        lifecycle, _, recorder, _, _, _, _ = _make_lifecycle()
        _wire_callbacks(lifecycle)
        recorder.is_recording = True

        with patch.object(lifecycle, 'stop_recording') as mock_stop:
            lifecycle.cleanup()
            mock_stop.assert_called_once()

    def test_cleanup_waits_for_processing_thread(self):
        """正常系: 処理スレッドの完了を待機する"""
        lifecycle, _, recorder, _, th, _, _ = _make_lifecycle()
        _wire_callbacks(lifecycle)
        recorder.is_recording = False

        lifecycle.cleanup()

        th.wait_for_processing.assert_called_once_with(5.0)

    def test_cleanup_warns_when_processing_not_finished(self, caplog):
        """異常系: 待機しても処理が終わらなければ警告を出す"""
        lifecycle, _, recorder, _, th, _, _ = _make_lifecycle()
        _wire_callbacks(lifecycle)
        recorder.is_recording = False
        th.wait_for_processing.return_value = False

        lifecycle.cleanup()

        assert '処理スレッドが時間内に終了しませんでした' in caplog.text
