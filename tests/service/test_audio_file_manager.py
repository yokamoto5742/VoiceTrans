import logging
import os
import time
import wave
from unittest.mock import patch

from service.audio_file_manager import AudioFileManager
from tests.conftest import dict_to_app_config


def _config(temp_dir, channels: int = 1):
    return dict_to_app_config({
        'PATHS': {'TEMP_DIR': str(temp_dir)},
        'AUDIO': {'CHANNELS': str(channels)},
    })


class TestAudioFileManagerSaveAudio:
    """AudioFileManager.save_audioのテストクラス"""

    test_frames = [b'\x01\x00', b'\x02\x00', b'\x03\x00']

    @patch('service.audio_file_manager.datetime')
    def test_save_audio_success(self, mock_datetime, tmp_path):
        """正常系: 音声ファイル保存成功"""
        mock_datetime.now.return_value.strftime.return_value = "20240101_120000"

        manager = AudioFileManager(_config(tmp_path))
        result = manager.save_audio(self.test_frames, 16000)

        assert result is not None
        assert result == os.path.join(str(tmp_path), 'audio_20240101_120000.wav')
        with wave.open(result, 'rb') as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 16000
            assert wf.readframes(wf.getnframes()) == b'\x01\x00\x02\x00\x03\x00'

    def test_save_audio_creates_temp_dir(self, tmp_path):
        """正常系: 保存先のディレクトリがなければ作成する"""
        temp_dir = tmp_path / 'new_dir'

        manager = AudioFileManager(_config(temp_dir))
        result = manager.save_audio(self.test_frames, 16000)

        assert result is not None
        assert os.path.exists(result)

    def test_save_audio_empty_frames(self, tmp_path):
        """境界値: 空のフレームデータ"""
        manager = AudioFileManager(_config(tmp_path))
        result = manager.save_audio([], 16000)

        assert result is not None
        with wave.open(result, 'rb') as wf:
            assert wf.getnframes() == 0

    def test_save_audio_stereo_channels(self, tmp_path):
        """正常系: ステレオ音声の保存"""
        manager = AudioFileManager(_config(tmp_path, channels=2))
        result = manager.save_audio([b'\x01\x00\x02\x00'], 16000)

        assert result is not None
        with wave.open(result, 'rb') as wf:
            assert wf.getnchannels() == 2

    def test_save_audio_different_sample_rates(self, tmp_path):
        """正常系: 異なるサンプルレート"""
        manager = AudioFileManager(_config(tmp_path))
        result = manager.save_audio(self.test_frames, 44100)

        assert result is not None
        with wave.open(result, 'rb') as wf:
            assert wf.getframerate() == 44100

    @patch('service.audio_file_manager.open', side_effect=OSError("write error"))
    def test_save_audio_write_error(self, mock_open, tmp_path):
        """異常系: ファイル書き込みエラー"""
        manager = AudioFileManager(_config(tmp_path))
        result = manager.save_audio(self.test_frames, 16000)

        assert result is None

    def test_save_audio_logging(self, tmp_path, caplog):
        """ログ出力の確認"""
        caplog.set_level(logging.INFO)

        manager = AudioFileManager(_config(tmp_path))
        result = manager.save_audio(self.test_frames, 16000)

        assert result is not None
        assert "音声ファイル保存完了" in caplog.text


class TestAudioFileManagerPerformance:
    """AudioFileManagerのパフォーマンステスト"""

    def test_large_audio_data_performance(self, tmp_path):
        """大量音声データの処理性能テスト"""
        large_frames = [b'x' * 1024 for _ in range(160)]
        manager = AudioFileManager(_config(tmp_path))

        start_time = time.time()
        result = manager.save_audio(large_frames, 16000)
        end_time = time.time()

        assert result is not None
        assert (end_time - start_time) < 1.0


class TestAudioFileManagerCleanup:
    """AudioFileManager.cleanup_temp_filesのテストクラス"""

    def setup_method(self):
        self.mock_config = {
            'PATHS': {
                'TEMP_DIR': '/test/temp',
                'CLEANUP_MINUTES': '240'
            },
            'AUDIO': {
                'CHANNELS': '1'
            }
        }

    @patch('service.audio_file_manager.glob.glob')
    @patch('service.audio_file_manager.os.path.getmtime')
    @patch('service.audio_file_manager.os.remove')
    @patch('service.audio_file_manager.datetime')
    def test_cleanup_removes_old_files(self, mock_datetime, mock_remove, mock_getmtime, mock_glob):
        """正常系: 古いファイルが削除される"""
        from datetime import datetime as real_datetime, timedelta
        now = real_datetime(2024, 1, 1, 12)
        mock_datetime.now.return_value = now
        mock_datetime.fromtimestamp.return_value = now - timedelta(minutes=300)

        mock_glob.return_value = ['/test/temp/audio_old.wav']

        manager = AudioFileManager(dict_to_app_config(self.mock_config))
        manager.cleanup_temp_files()

        mock_remove.assert_called_once_with('/test/temp/audio_old.wav')

    @patch('service.audio_file_manager.glob.glob')
    @patch('service.audio_file_manager.os.path.getmtime')
    @patch('service.audio_file_manager.os.remove')
    @patch('service.audio_file_manager.datetime')
    def test_cleanup_keeps_recent_files(self, mock_datetime, mock_remove, mock_getmtime, mock_glob):
        """正常系: 新しいファイルは削除されない"""
        from datetime import datetime as real_datetime, timedelta
        now = real_datetime(2024, 1, 1, 12)
        mock_datetime.now.return_value = now
        mock_datetime.fromtimestamp.return_value = now - timedelta(minutes=10)

        mock_glob.return_value = ['/test/temp/audio_recent.wav']

        manager = AudioFileManager(dict_to_app_config(self.mock_config))
        manager.cleanup_temp_files()

        mock_remove.assert_not_called()

    @patch('service.audio_file_manager.glob.glob')
    def test_cleanup_no_files(self, mock_glob):
        """境界値: 対象ファイルなし"""
        mock_glob.return_value = []

        manager = AudioFileManager(dict_to_app_config(self.mock_config))
        manager.cleanup_temp_files()  # エラーなく完了

    @patch('service.audio_file_manager.glob.glob')
    @patch('service.audio_file_manager.os.path.getmtime')
    @patch('service.audio_file_manager.os.remove')
    @patch('service.audio_file_manager.datetime')
    def test_cleanup_file_remove_error_continues(
        self, mock_datetime, mock_remove, mock_getmtime, mock_glob, caplog
    ):
        """異常系: 1ファイルの削除失敗でも残りのファイルの処理を継続する"""
        from datetime import datetime as real_datetime, timedelta
        caplog.set_level(logging.ERROR)
        now = real_datetime(2024, 1, 1, 12)
        mock_datetime.now.return_value = now
        mock_datetime.fromtimestamp.return_value = now - timedelta(minutes=300)

        mock_glob.return_value = ['/test/temp/audio_1.wav', '/test/temp/audio_2.wav']
        # 1件目の削除は失敗、2件目は成功
        mock_remove.side_effect = [PermissionError("ファイルがロックされています"), None]

        manager = AudioFileManager(dict_to_app_config(self.mock_config))
        manager.cleanup_temp_files()

        # 2件ともremoveを試みる
        assert mock_remove.call_count == 2
        assert "ファイル削除中にエラーが発生しました" in caplog.text

    @patch('service.audio_file_manager.glob.glob')
    def test_cleanup_outer_error_logged(self, mock_glob, caplog):
        """異常系: glob処理自体が失敗した場合にエラーログが出力される"""
        caplog.set_level(logging.ERROR)
        mock_glob.side_effect = OSError("glob失敗")

        manager = AudioFileManager(dict_to_app_config(self.mock_config))
        manager.cleanup_temp_files()

        assert "クリーンアップ処理中にエラーが発生しました" in caplog.text
