import logging
import threading
import traceback
from typing import Any, Callable, Dict, List, Optional

from app.ui_queue_processor import UIQueueProcessor
from external_service.gemini_transcribe_api import (
    is_source_text_within_limit,
    transcribe_audio,
    transcribe_pcm,
)
from service.audio_file_manager import AudioFileManager
from service.text_transformer import (
    load_replacements,
    process_punctuation,
    remove_ja_spaces,
    replace_text,
)
from utils.app_config import AppConfig


class TranscriptionHandler:

    def __init__(
            self,
            config: AppConfig,
            client: Any,
            audio_file_manager: AudioFileManager,
            ui_processor: UIQueueProcessor,
            use_punctuation: bool,
            replacements: Dict[str, str]
    ):
        self.config = config
        self.client = client
        self.audio_file_manager = audio_file_manager
        self.ui_processor = ui_processor
        self.use_punctuation = use_punctuation
        self.replacements = replacements

        self.cancel_processing = False
        self.processing_thread: Optional[threading.Thread] = None

    def is_processing(self) -> bool:
        return self.processing_thread is not None and self.processing_thread.is_alive()

    def start_transcription(
            self,
            frames: List[bytes],
            sample_rate: int,
            on_complete: Callable[[str], None],
            on_error: Callable[[str], None],
            source_text: Optional[str] = None
    ) -> None:
        """音声フレームの文字起こしを処理スレッドで開始する"""
        self._start_thread(
            self.transcribe_frames, frames, sample_rate, on_complete, on_error, source_text
        )

    def start_file_transcription(
            self,
            file_path: str,
            on_complete: Callable[[str], None],
            on_error: Callable[[str], None]
    ) -> None:
        """保存した音声ファイルの文字起こしを処理スレッドで開始する"""
        self._start_thread(self.transcribe_file, file_path, on_complete, on_error)

    def _start_thread(self, target: Callable[..., None], *args: Any) -> None:
        self.processing_thread = threading.Thread(
            target=target,
            args=args,
            daemon=True,
            name='Transcription-Thread'
        )
        self.processing_thread.start()

    def transcribe_frames(
            self,
            frames: List[bytes],
            sample_rate: int,
            on_complete: Callable[[str], None],
            on_error: Callable[[str], None],
            source_text: Optional[str] = None
    ) -> None:
        """音声フレームを文字起こし処理する。source_text を渡すとその文章を音声で書き直す"""
        try:
            logging.info('音声フレーム処理開始')

            if self.cancel_processing:
                logging.info('処理がキャンセルされました')
                return

            if source_text is not None and not is_source_text_within_limit(source_text):
                raise ValueError('選択範囲が長すぎます。64KB以内で選択してください')

            pcm_bytes = b''.join(frames)

            # 保存はアーカイブ用途。API呼び出しを待たせないため別スレッドで実行する
            threading.Thread(
                target=self.audio_file_manager.save_audio,
                args=(frames, sample_rate),
                daemon=True,
                name='SaveAudio-Thread'
            ).start()

            logging.info('文字起こし開始')
            transcription = transcribe_pcm(
                pcm_bytes,
                sample_rate,
                self.client,
                self.config.audio_channels,
                source_text,
            )

            if not transcription:
                raise ValueError('音声ファイルの文字起こしに失敗しました')

            logging.debug(f'テキスト整形開始: use_punctuation={self.use_punctuation}')
            transcription = self.transform_text(transcription)
            logging.debug('テキスト整形完了')

            if self.cancel_processing:
                logging.info('処理がキャンセルされました')
                return

            logging.debug('UI更新をスケジュール')
            self.ui_processor.schedule_callback(on_complete, transcription)
            logging.debug('UI更新スケジュール完了')

        except Exception as e:
            logging.error(f'文字起こし処理中にエラー: {str(e)}')
            logging.debug(f'詳細: {traceback.format_exc()}')
            self.ui_processor.schedule_callback(on_error, str(e))

    def transcribe_file(
            self,
            file_path: str,
            on_complete: Callable[[str], None],
            on_error: Callable[[str], None]
    ) -> None:
        """保存した音声ファイルを文字起こしし、結果を UI スレッドに返す"""
        try:
            transcription = transcribe_audio(file_path, self.client)
            if not transcription:
                raise ValueError('音声ファイルの処理に失敗しました')
            self.ui_processor.schedule_callback(on_complete, self.transform_text(transcription))
        except Exception as e:
            logging.error(f'音声ファイルの文字起こし中にエラー: {str(e)}')
            self.ui_processor.schedule_callback(on_error, str(e))

    def transform_text(self, text: str) -> str:
        """空白除去→置換→句読点処理の順にテキストを整形する

        句読点処理を最後に置くことで、置換ルール（例: '？'→'。'）が
        句読点なし設定を打ち消さないようにする
        """
        replaced = replace_text(remove_ja_spaces(text), self.replacements)
        return process_punctuation(replaced, self.use_punctuation)

    def reload_replacements(self) -> None:
        """置換辞書ファイルを再読み込みする"""
        self.replacements = load_replacements(self.config.replacements_file)

    def set_transcription_mode(self, mode: str) -> None:
        """APIクライアントの文字起こしモードを切り替える"""
        self.client.mode = mode

    def wait_for_processing(self, timeout: float = 5.0) -> bool:
        """処理スレッドの完了を待機する。時間内に終われば True を返す"""
        if self.processing_thread is None or not self.processing_thread.is_alive():
            return True
        logging.info('処理スレッドの完了を待機中...')
        self.processing_thread.join(timeout=timeout)
        return not self.processing_thread.is_alive()

    def cancel(self) -> None:
        """処理をキャンセルする"""
        self.cancel_processing = True

    def reset_cancel(self) -> None:
        """キャンセルフラグをリセットする"""
        self.cancel_processing = False
