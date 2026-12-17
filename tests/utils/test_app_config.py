import os
from unittest.mock import patch

import pytest

from tests.conftest import dict_to_app_config


class TestAppConfigAudio:
    """音声設定プロパティのテストクラス"""

    def test_audio_defaults(self):
        """正常系: デフォルト値"""
        config = dict_to_app_config({})
        assert config.audio_sample_rate == 16000
        assert config.audio_channels == 1
        assert config.audio_chunk == 1024

    def test_audio_custom_values(self):
        """正常系: カスタム値"""
        config = dict_to_app_config({'AUDIO': {'SAMPLE_RATE': '44100', 'CHANNELS': '2', 'CHUNK': '2048'}})
        assert config.audio_sample_rate == 44100
        assert config.audio_channels == 2
        assert config.audio_chunk == 2048


class TestAppConfigPaths:
    """パス設定プロパティのテストクラス"""

    def test_temp_dir_default(self):
        """正常系: デフォルト値"""
        assert dict_to_app_config({}).temp_dir == 'temp'

    def test_temp_dir_custom(self):
        """正常系: カスタム値"""
        config = dict_to_app_config({'PATHS': {'TEMP_DIR': '/custom/temp'}})
        assert config.temp_dir == '/custom/temp'

    def test_cleanup_minutes_default(self):
        """正常系: デフォルト値"""
        assert dict_to_app_config({}).cleanup_minutes == 30

    def test_replacements_file_configured(self):
        """正常系: 絶対パスはそのまま返す"""
        config = dict_to_app_config({'PATHS': {'REPLACEMENTS_FILE': 'C:/custom/replacements.txt'}})
        assert config.replacements_file == 'C:/custom/replacements.txt'

    def test_replacements_file_relative(self):
        """正常系: 相対パスはdataディレクトリから解決される"""
        config = dict_to_app_config({'PATHS': {'REPLACEMENTS_FILE': 'replacements.txt'}})
        path = config.replacements_file
        assert path.endswith('replacements.txt')
        assert 'data' in path

    def test_replacements_file_default_dev(self):
        """正常系: 未設定時はdata/replacements.txtを返す"""
        config = dict_to_app_config({})
        with patch('sys.frozen', False, create=True):
            path = config.replacements_file
        assert path.endswith('replacements.txt')
        assert 'data' in path

    def test_replacements_file_default_frozen(self):
        """正常系: 実行ファイル実行時のデフォルトパス"""
        import os
        config = dict_to_app_config({})
        with patch('sys.frozen', True, create=True), patch('sys._MEIPASS', '/mocked/meipass', create=True):
            path = config.replacements_file
        assert path == os.path.join('/mocked/meipass', 'replacements.txt')


class TestAppConfigFormatting:
    """フォーマット設定プロパティのテストクラス"""

    def test_use_punctuation_default(self):
        """正常系: デフォルト値"""
        assert dict_to_app_config({}).use_punctuation is False

    def test_use_punctuation_custom(self):
        """正常系: カスタム値"""
        config = dict_to_app_config({'FORMATTING': {'USE_PUNCTUATION': 'True'}})
        assert config.use_punctuation is True

    def test_use_punctuation_setter(self):
        """正常系: setterで変更可能"""
        config = dict_to_app_config({'FORMATTING': {'USE_PUNCTUATION': 'False'}})
        config.use_punctuation = True
        assert config.use_punctuation is True

    def test_use_comma_setter(self):
        """正常系: use_commaのsetter"""
        config = dict_to_app_config({'FORMATTING': {'USE_COMMA': 'False'}})
        config.use_comma = True
        assert config.use_comma is True


class TestAppConfigKeys:
    """キー設定プロパティのテストクラス"""

    def test_keys_defaults(self):
        """正常系: デフォルト値"""
        config = dict_to_app_config({})
        assert config.toggle_recording_key == 'pause'
        assert config.exit_app_key == 'esc'
        assert config.reload_audio_key == 'f8'
        assert config.toggle_punctuation_key == 'f9'
        assert config.edit_selection_key == 'scroll_lock'

    def test_keys_custom(self):
        """正常系: カスタム値"""
        config = dict_to_app_config({'KEYS': {
            'TOGGLE_RECORDING': 'f1',
            'EXIT_APP': 'f2',
        }})
        assert config.toggle_recording_key == 'f1'
        assert config.exit_app_key == 'f2'


class TestAppConfigRecording:
    """録音設定プロパティのテストクラス"""

    def test_auto_stop_timer_default(self):
        """正常系: デフォルト値"""
        assert dict_to_app_config({}).auto_stop_timer == 60

    def test_auto_stop_timer_custom(self):
        """正常系: カスタム値"""
        config = dict_to_app_config({'RECORDING': {'AUTO_STOP_TIMER': '120'}})
        assert config.auto_stop_timer == 120


class TestAppConfigGemini:
    """Gemini設定プロパティのテストクラス"""

    def test_gemini_defaults(self):
        """正常系: デフォルト値"""
        config = dict_to_app_config({})
        assert config.gemini_model == 'gemini-3.5-transcribe'
        assert config.gemini_language_codes == ['ja-JP']
        assert config.gemini_mode == 'verbatim'
        assert config.gemini_custom_vocabulary_file == ''

    def test_gemini_custom(self):
        """正常系: カスタム値"""
        config = dict_to_app_config({
            'GEMINI': {'MODEL': 'gemini-3.5-transcribe-live', 'LANGUAGE_CODES': 'en-US'}
        })
        assert config.gemini_model == 'gemini-3.5-transcribe-live'
        assert config.gemini_language_codes == ['en-US']

    def test_gemini_multiple_languages(self):
        """正常系: カンマ区切りで複数言語"""
        config = dict_to_app_config({'GEMINI': {'LANGUAGE_CODES': 'ja-JP, en-US'}})
        assert config.gemini_language_codes == ['ja-JP', 'en-US']

    def test_gemini_language_codes_empty_falls_back(self):
        """異常系: 空指定ならデフォルトのja-JPを使う"""
        config = dict_to_app_config({'GEMINI': {'LANGUAGE_CODES': ' , '}})
        assert config.gemini_language_codes == ['ja-JP']

    def test_gemini_mode_smart(self):
        """正常系: smartモードを指定"""
        config = dict_to_app_config({'GEMINI': {'MODE': 'smart'}})
        assert config.gemini_mode == 'smart'

    def test_gemini_mode_normalizes_case(self):
        """正常系: 大文字や前後空白を正規化する"""
        config = dict_to_app_config({'GEMINI': {'MODE': ' Smart '}})
        assert config.gemini_mode == 'smart'

    def test_gemini_mode_invalid_falls_back(self):
        """異常系: 不正なmodeはverbatimにフォールバック"""
        config = dict_to_app_config({'GEMINI': {'MODE': 'fancy'}})
        assert config.gemini_mode == 'verbatim'

    def test_gemini_mode_setter_normalizes_case(self):
        """正常系: setterは大文字や前後空白を正規化する"""
        config = dict_to_app_config({'GEMINI': {'MODE': 'verbatim'}})
        config.gemini_mode = ' Smart '
        assert config.gemini_mode == 'smart'

    def test_gemini_mode_setter_rejects_invalid(self):
        """異常系: setterは不正なモードを拒否し設定を保つ"""
        config = dict_to_app_config({'GEMINI': {'MODE': 'smart'}})
        with pytest.raises(ValueError):
            config.gemini_mode = 'fancy'
        assert config.gemini_mode == 'smart'

    def test_gemini_custom_vocabulary_file_resolved_from_data_dir(self):
        """正常系: 相対パスはdataディレクトリから解決"""
        config = dict_to_app_config({'GEMINI': {'CUSTOM_VOCABULARY_FILE': 'technical_terms.txt'}})
        resolved = config.gemini_custom_vocabulary_file
        assert os.path.isabs(resolved)
        assert resolved.endswith('technical_terms.txt')

    def test_gemini_custom_vocabulary_file_absolute_kept(self, tmp_path):
        """正常系: 絶対パスはそのまま返す"""
        absolute = str(tmp_path / 'terms.txt')
        config = dict_to_app_config({'GEMINI': {'CUSTOM_VOCABULARY_FILE': absolute}})
        assert config.gemini_custom_vocabulary_file == absolute


class TestAppConfigRawConfig:
    """内部_configプロパティのテストクラス"""

    def test_raw_config_returns_configparser(self):
        """正常系: 内部_configはConfigParserオブジェクト"""
        import configparser
        config = dict_to_app_config({'AUDIO': {'SAMPLE_RATE': '16000'}})
        assert isinstance(config._config, configparser.ConfigParser)
        assert config._config['AUDIO']['SAMPLE_RATE'] == '16000'
