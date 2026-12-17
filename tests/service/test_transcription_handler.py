import time
from unittest.mock import Mock, patch

from service.audio_file_manager import AudioFileManager
from service.transcription_handler import TranscriptionHandler
from app.ui_queue_processor import UIQueueProcessor
from tests.conftest import dict_to_app_config


def _make_handler(
    use_punctuation: bool = False,
    config_dict: dict | None = None,
    replacements: dict | None = None,
):
    if config_dict is None:
        config_dict = {
            'GEMINI': {'MODEL': 'gemini-3.5-transcribe', 'LANGUAGE_CODES': 'ja-JP'},
            'PATHS': {'TEMP_DIR': '/test/temp'},
            'FORMATTING': {'USE_PUNCTUATION': str(use_punctuation)},
        }
    config = dict_to_app_config(config_dict)
    client = Mock()
    audio_file_manager = Mock(spec=AudioFileManager)
    ui_processor = Mock(spec=UIQueueProcessor)
    ui_processor.is_ui_valid.return_value = True
    ui_processor.is_shutting_down = False
    handler = TranscriptionHandler(
        config, client, audio_file_manager, ui_processor, replacements or {}
    )
    return handler, config, client, audio_file_manager, ui_processor


def _wait_until_called(mock_obj, timeout: float = 1.0) -> bool:
    """別スレッドで実行されるモック呼び出しの完了を待つ"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and not mock_obj.called:
        time.sleep(0.01)
    return mock_obj.called


class TestTranscriptionHandlerInit:
    """TranscriptionHandler初期化のテストクラス"""

    def test_init_success(self):
        """正常系: TranscriptionHandlerの正常初期化"""
        handler, config, client, audio_file_manager, ui_processor = _make_handler()

        assert handler.config == config
        assert handler.client == client
        assert handler.audio_file_manager == audio_file_manager
        assert handler.ui_processor == ui_processor
        assert handler.cancel_processing is False
        assert handler.processing_thread is None


class TestTranscriptionHandlerTranscribeFrames:
    """TranscriptionHandlerのtranscribe_frames()メソッドのテストクラス"""

    def setup_method(self):
        self.mock_on_complete = Mock()
        self.mock_on_error = Mock()

    @patch('service.transcription_handler.transcribe_pcm')
    @patch('service.transcription_handler.process_punctuation')
    def test_transcribe_frames_success(self, mock_process_punct, mock_transcribe_pcm):
        """正常系: 音声フレームの文字起こし成功"""
        handler, _, _, audio_file_manager, ui_processor = _make_handler()
        frames = [b'audio_data_1', b'audio_data_2']
        sample_rate = 16000
        mock_transcribe_pcm.return_value = "文字起こし結果"
        mock_process_punct.return_value = "文字起こし結果"

        handler.transcribe_frames(frames, sample_rate, self.mock_on_complete, self.mock_on_error)

        assert _wait_until_called(audio_file_manager.save_audio)
        audio_file_manager.save_audio.assert_called_once_with(frames, sample_rate)
        mock_transcribe_pcm.assert_called_once_with(
            b'audio_data_1audio_data_2', sample_rate, handler.client, 'verbatim', 1, None
        )
        mock_process_punct.assert_called_once_with("文字起こし結果", False)
        ui_processor.schedule_callback.assert_called_once_with(
            self.mock_on_complete, "文字起こし結果"
        )

    @patch('service.transcription_handler.transcribe_pcm')
    def test_transcribe_frames_passes_source_text(self, mock_transcribe_pcm):
        """正常系: 音声編集では選択範囲をAPIに渡し、結果も整形する"""
        handler, _, _, _, ui_processor = _make_handler()
        mock_transcribe_pcm.return_value = "書き直した文章。"

        handler.transcribe_frames(
            [b'audio'], 16000, self.mock_on_complete, self.mock_on_error, "元の文章"
        )

        mock_transcribe_pcm.assert_called_once_with(
            b'audio', 16000, handler.client, 'verbatim', 1, "元の文章"
        )
        ui_processor.schedule_callback.assert_called_once_with(
            self.mock_on_complete, "書き直した文章"
        )

    @patch('service.transcription_handler.transcribe_pcm')
    def test_transcribe_frames_rejects_too_long_source_text(self, mock_transcribe_pcm):
        """異常系: 64KBを超える選択範囲はAPIを呼ばずにエラーを通知する"""
        handler, _, _, audio_file_manager, ui_processor = _make_handler()

        handler.transcribe_frames(
            [b'audio'], 16000, self.mock_on_complete, self.mock_on_error, 'あ' * 30000
        )

        mock_transcribe_pcm.assert_not_called()
        audio_file_manager.save_audio.assert_not_called()
        args = ui_processor.schedule_callback.call_args[0]
        assert args[0] == self.mock_on_error
        assert "選択範囲が長すぎます" in args[1]

    @patch('service.transcription_handler.transcribe_pcm')
    def test_transcribe_frames_save_failure_does_not_abort(self, mock_transcribe_pcm):
        """save_audioの失敗は認識処理を止めない(アーカイブ用途のため)"""
        handler, _, _, audio_file_manager, ui_processor = _make_handler()
        audio_file_manager.save_audio.return_value = None
        mock_transcribe_pcm.return_value = "結果"

        handler.transcribe_frames(
            [b'audio_data'], 16000, self.mock_on_complete, self.mock_on_error
        )

        mock_transcribe_pcm.assert_called_once()
        ui_processor.schedule_callback.assert_called_once_with(
            self.mock_on_complete, "結果"
        )

    @patch('service.transcription_handler.transcribe_pcm')
    def test_transcribe_frames_transcription_fails(self, mock_transcribe_pcm):
        """異常系: 文字起こし失敗"""
        handler, _, _, _, ui_processor = _make_handler()
        mock_transcribe_pcm.return_value = None

        handler.transcribe_frames(
            [b'audio_data'], 16000, self.mock_on_complete, self.mock_on_error
        )

        ui_processor.schedule_callback.assert_called_once()
        args = ui_processor.schedule_callback.call_args[0]
        assert args[0] == self.mock_on_error
        assert "音声ファイルの文字起こしに失敗しました" in args[1]

    def test_transcribe_frames_cancelled_before_save(self):
        """異常系: 保存前にキャンセル"""
        handler, _, _, audio_file_manager, ui_processor = _make_handler()
        handler.cancel_processing = True

        handler.transcribe_frames(
            [b'audio_data'], 16000, self.mock_on_complete, self.mock_on_error
        )

        audio_file_manager.save_audio.assert_not_called()
        ui_processor.schedule_callback.assert_not_called()

    @patch('service.transcription_handler.transcribe_pcm')
    @patch('service.transcription_handler.process_punctuation')
    def test_transcribe_frames_cancelled_before_ui_update(
        self, mock_process_punct, mock_transcribe_pcm
    ):
        """異常系: UI更新前にキャンセル"""
        handler, _, _, _, ui_processor = _make_handler()
        mock_process_punct.return_value = "結果"

        def cancel_after_transcribe(*_, **__):
            handler.cancel_processing = True
            return "結果"

        mock_transcribe_pcm.side_effect = cancel_after_transcribe

        handler.transcribe_frames(
            [b'audio_data'], 16000, self.mock_on_complete, self.mock_on_error
        )

        ui_processor.schedule_callback.assert_not_called()

    @patch('service.transcription_handler.transcribe_pcm')
    def test_transcribe_frames_with_exception(self, mock_transcribe_pcm):
        """異常系: 処理中に例外発生"""
        handler, _, _, _, ui_processor = _make_handler()
        mock_transcribe_pcm.side_effect = Exception("文字起こしエラー")

        handler.transcribe_frames(
            [b'audio_data'], 16000, self.mock_on_complete, self.mock_on_error
        )

        ui_processor.schedule_callback.assert_called_once()
        args = ui_processor.schedule_callback.call_args[0]
        assert args[0] == self.mock_on_error


class TestTranscriptionHandlerTranscribeFile:
    """TranscriptionHandlerのtranscribe_file()メソッドのテストクラス"""

    def setup_method(self):
        self.mock_on_complete = Mock()
        self.mock_on_error = Mock()

    @patch('service.transcription_handler.transcribe_audio')
    @patch('service.transcription_handler.process_punctuation')
    def test_transcribe_file_success(self, mock_process_punct, mock_transcribe_audio):
        """正常系: 音声ファイル処理成功"""
        handler, _, _, _, ui_processor = _make_handler()
        mock_transcribe_audio.return_value = "文字起こし結果"
        mock_process_punct.return_value = "処理済み結果"

        handler.transcribe_file('/test/audio.wav', self.mock_on_complete, self.mock_on_error)

        mock_transcribe_audio.assert_called_once_with(
            '/test/audio.wav', handler.client, 'verbatim'
        )
        mock_process_punct.assert_called_once_with("文字起こし結果", False)
        ui_processor.schedule_callback.assert_called_once_with(self.mock_on_complete, "処理済み結果")

    @patch('service.transcription_handler.transcribe_audio')
    def test_transcribe_file_transcription_fails(self, mock_transcribe_audio):
        """異常系: 文字起こし失敗"""
        handler, _, _, _, ui_processor = _make_handler()
        mock_transcribe_audio.return_value = None

        handler.transcribe_file('/test/audio.wav', self.mock_on_complete, self.mock_on_error)

        ui_processor.schedule_callback.assert_called_once_with(self.mock_on_error, '音声ファイルの処理に失敗しました')

    @patch('service.transcription_handler.transcribe_audio')
    def test_transcribe_file_with_exception(self, mock_transcribe_audio):
        """異常系: 処理中に例外発生"""
        handler, _, _, _, ui_processor = _make_handler()
        mock_transcribe_audio.side_effect = Exception("処理エラー")

        handler.transcribe_file('/test/audio.wav', self.mock_on_complete, self.mock_on_error)

        ui_processor.schedule_callback.assert_called_once_with(self.mock_on_error, '処理エラー')


class TestTranscriptionHandlerWaitForProcessing:
    """TranscriptionHandlerのwait_for_processing()メソッドのテストクラス"""

    def setup_method(self):
        self.handler, *_ = _make_handler()

    def test_wait_for_processing_no_thread(self):
        """正常系: 処理スレッドなし"""
        assert self.handler.wait_for_processing() is True

    def test_wait_for_processing_thread_completes(self):
        """正常系: 処理スレッドが完了"""
        mock_thread = Mock()
        mock_thread.is_alive.return_value = False
        self.handler.processing_thread = mock_thread

        assert self.handler.wait_for_processing() is True
        mock_thread.join.assert_not_called()

    def test_wait_for_processing_thread_alive(self):
        """正常系: 処理スレッドが実行中"""
        mock_thread = Mock()
        mock_thread.is_alive.side_effect = [True, False]
        self.handler.processing_thread = mock_thread

        result = self.handler.wait_for_processing(timeout=1.0)

        mock_thread.join.assert_called_once_with(timeout=1.0)
        assert result is True

    def test_wait_for_processing_timeout(self):
        """異常系: タイムアウト"""
        mock_thread = Mock()
        mock_thread.is_alive.return_value = True
        self.handler.processing_thread = mock_thread

        result = self.handler.wait_for_processing(timeout=0.1)

        mock_thread.join.assert_called_once_with(timeout=0.1)
        assert result is False


class TestTranscriptionHandlerStartTranscription:
    """start_transcription()とis_processing()のテストクラス"""

    def test_is_processing_false_without_thread(self):
        """正常系: 処理スレッドがなければ処理中ではない"""
        handler, *_ = _make_handler()

        assert handler.is_processing() is False

    def test_start_transcription_runs_in_thread(self):
        """正常系: 文字起こしを処理スレッドで実行し、終われば処理中でなくなる"""
        handler, *_ = _make_handler()
        on_complete = Mock()
        on_error = Mock()

        with patch.object(handler, 'transcribe_frames') as mock_transcribe:
            handler.start_transcription([b'audio'], 16000, on_complete, on_error, '元の文章')
            assert handler.wait_for_processing(1.0) is True

        mock_transcribe.assert_called_once_with([b'audio'], 16000, on_complete, on_error, '元の文章')
        assert handler.is_processing() is False


class TestTranscriptionHandlerCancelAndReset:
    """TranscriptionHandlerのcancel()とreset_cancel()のテストクラス"""

    def test_cancel(self):
        """正常系: 処理をキャンセル"""
        handler, *_ = _make_handler()

        assert handler.cancel_processing is False
        handler.cancel()
        assert handler.cancel_processing is True

    def test_reset_cancel(self):
        """正常系: キャンセルフラグをリセット"""
        handler, *_ = _make_handler()

        handler.cancel_processing = True
        handler.reset_cancel()
        assert handler.cancel_processing is False


class TestTranscriptionHandlerTransformText:
    """TranscriptionHandlerのtransform_text()のテストクラス"""

    def test_transform_applies_replacements(self):
        """正常系: 空白除去後に置換辞書が適用される"""
        handler, *_ = _make_handler(use_punctuation=True, replacements={'ＡＢＣ': 'ABC'})

        assert handler.transform_text('ＡＢＣ 検査 です。') == 'ABC検査です。'

    def test_transform_runs_punctuation_after_replacement(self):
        """回帰: 句読点なし設定を '？'→'。' の置換が打ち消さない"""
        handler, *_ = _make_handler(use_punctuation=False, replacements={'？': '。'})

        assert handler.transform_text('これは検査ですか？はい、そうです。') == 'これは検査ですかはいそうです'

    def test_transform_keeps_replaced_punctuation_when_enabled(self):
        """正常系: 句読点ありなら置換で生成された句点は残る"""
        handler, *_ = _make_handler(use_punctuation=True, replacements={'？': '。'})

        assert handler.transform_text('これは検査ですか？') == 'これは検査ですか。'

    def test_transform_follows_config_change(self):
        """正常系: 句読点の設定を切り替えると次の整形から反映される"""
        handler, config, *_ = _make_handler(use_punctuation=True)

        config.use_punctuation = False

        assert handler.transform_text('はい、そうです。') == 'はいそうです'


class TestTranscriptionHandlerReloadReplacements:
    """TranscriptionHandlerのreload_replacements()のテストクラス"""

    def test_reload_replacements_reads_updated_file(self, tmp_path):
        """正常系: 保存後のファイル内容が再起動なしで反映される"""
        replacements_file = tmp_path / 'replacements.txt'
        replacements_file.write_text('旧,古い\n', encoding='utf-8')
        config_dict = {
            'GEMINI': {'MODEL': 'gemini-3.5-transcribe', 'LANGUAGE_CODES': 'ja-JP'},
            'PATHS': {'TEMP_DIR': '/test/temp', 'REPLACEMENTS_FILE': str(replacements_file)}
        }
        handler, *_ = _make_handler(config_dict=config_dict, replacements={'旧': '古い'})

        replacements_file.write_text('新,あたらしい\n', encoding='utf-8')
        handler.reload_replacements()

        assert handler.replacements == {'新': 'あたらしい'}
