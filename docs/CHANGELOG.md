# 変更履歴

このプロジェクトのすべての重要な変更は、このファイルに記録されます。

フォーマットは [Keep a Changelog](https://keepachangelog.com/ja/1.1.0/) に基づいており、
バージョン番号は [Semantic Versioning](https://semver.org/lang/ja/) に従っています。

## [Unreleased]

## [1.1.10] - 2026-12-17

### 変更
- 自動停止の時間に達したとき、録音を止めるだけにして、アプリは終了しないようにした。自動停止までに録音した音声は文字起こしされて貼り付けられ、アプリは起動したままになる
- 自動停止の通知を「アプリケーションを終了します」から「音声入力を停止しました」に変更した
- README の自動停止の説明と FAQ を、新しい動作に合わせて更新した

### 修正
- 自動停止でアプリが1秒後に終了するとき、文字起こしの結果が捨てられて、話した内容が貼り付けられずに終わることがあった問題を修正した

## [1.1.9] - 2026-12-17

### 変更
- 句読点の設定を `AppConfig`、`RecordingLifecycle`、`TranscriptionHandler` の3か所で同期するのをやめ、`TranscriptionHandler.transform_text` が設定を直接読むようにした。`RecordingLifecycle.use_punctuation` と `TranscriptionHandler` の `use_punctuation` 引数を削除した
- 文字起こしモードの二重管理をやめ、設定のモードを `transcribe_pcm` と `transcribe_audio` に引数で渡すようにした。`GeminiTranscribeClient.mode` と `set_transcription_mode` を削除した
- 画面から見た動作は変わらない

## [1.1.8] - 2026-12-17

### 変更
- 音声再読込と音声ファイル選択で、`UIComponents` に `load_audio_file` を渡して `RecordingLifecycle.handle_audio_file` を直接呼ぶようにした
- `<<LoadAudioFile>>` 仮想イベントと `clipboard_get` による受け渡しを削除した

### 修正
- 音声再読込や音声ファイル選択のとき、ファイルパスをクリップボード経由で受け渡していたため、コピーしておいた内容がファイルパスで上書きされていた問題を修正した。クリップボードを使わなくなったので、コピー内容は保たれる

## [1.1.7] - 2026-12-17

### 変更
- 録音中や前回の処理中は、音声ファイルの処理を始めないようにした
- 音声ファイルの処理に失敗したときも、録音時と同じエラー処理を通るようにした
- `TranscriptionHandler.handle_audio_file` を `transcribe_file` に改名し、処理スレッドで実行する `start_file_transcription` を追加した

### 修正
- 音声再読込や音声ファイル選択の文字起こしが UI スレッドで Gemini API を呼んでいたため、応答が返るまでウィンドウが固まり、「音声ファイル処理中...」の表示も出なかった問題を修正した。録音時と同じく処理スレッドで実行し、結果は UI キューで返すようにした。処理が終わるまで「音声ファイル処理中...」と表示される

## [1.1.6] - 2026-12-17

### 変更
- 処理スレッドの管理を `TranscriptionHandler` にまとめた。`start_transcription` と `is_processing` を追加し、`RecordingLifecycle` が `processing_thread` を外から代入しないようにした
- 終了時の待機を、`sleep` を50回繰り返すループから `wait_for_processing` に置き換えた
- 画面から見た動作は変わらない

### 修正
- 終了時に処理が時間内に終わらなかった場合、実際にはスレッドを止めていないのに「強制終了されました」とログに記録していた。実態に合わせて「時間内に終了しませんでした」という警告に変更した

## [1.1.5] - 2026-12-17

### 変更
- `UIComponents` へのコールバックを、文字列キーの辞書ではなく名前付き引数で渡すようにした。使われなくなった `update_callbacks` を削除し、`RecordingLifecycle` の `_ui_callbacks` 辞書も個別の属性に置き換えた
- 待機中のステータス文言の設定を `RecordingLifecycle` の `_reset_status` にまとめた
- `_safe_error_handler` と `_handle_error` に分かれていた2段のエラーハンドラを1つに統合した
- `KeyboardHandler` にあった同じ形のハンドラ5つを、汎用の `_schedule` にまとめた
- 画面から見た動作は変わらない

## [1.1.4] - 2026-12-17

### 変更
- `debug_mode` 設定を廃止した。`debug_mode = True` にしても `debug.log` には何も書かれていなかったため、`setup_debug_logging` と `config.ini` の `debug_mode` を削除した。詳しいログが必要な場合は `config.ini` の `log_level` を `DEBUG` にすると `VoiceTrans.log` に出力される。README の記述も合わせて更新した
- 実際には排他になっていなかった `ClipboardManager` の `_clipboard_lock` を削除した。動作は変わらない

### 修正
- 録音の保存のたびに PyAudio が作られたまま終了処理されず、PortAudio が残り続ける問題を修正した。WAV の組み立てを `external_service` の `pcm_to_wav` に一本化し、`_pcm_to_wav` から `pcm_to_wav` に改名した

## [1.1.3] - 2026-12-17

### 変更
- 呼び出し元のない未使用コードを削除した。`is_paste_available`、`NotificationManager` の `show_error_message` `show_status_message` `_update_status_label`、`get_log_info`、`UIComponents.callbacks`、`UIQueueProcessor.is_shutting_down`、`TranscriptionHandler` の `transcribe_*_func` 属性などが対象
- `NotificationManager` と `transcribe_pcm` `transcribe_audio` から、使われていない `config` 引数を削除した
- `process_punctuation`、`replace_text`、`safe_paste_text`、`is_ui_valid` の過剰な例外処理を整理し、不要な `_ui_lock` も削除した
- 画面から見た動作は変わらない

### 削除
- どこからも参照されていない設定項目 `use_comma` を、`config.ini` と `AppConfig` から削除した

## [1.1.2] - 2026-12-17

### 修正
- `config.ini` に `[GEMINI]` の `model` がない場合に、存在しない旧モデル名 `gemini-3.5-transcribe` が使われる問題を修正した。既定のモデルを `gemini-transcribe-1` に変更した

## [1.1.1] - 2026-12-17

### 修正
- 文字起こしが「404 Model 'gemini-transcribe-1' not found」で失敗する問題を修正した。Gemini クライアントの API バージョンを `v1beta` に指定した

## [1.1.0] - 2026-12-17

### 追加
- 選択した文章を声で書き直す音声編集機能を追加。文章を選んで `scroll_lock` キーを押し、「2文目を削除して」のように指示を話すと、Gemini Transcribe 1 の smart モードで書き直した文章に選択範囲が置き換わる
- 音声編集のホットキーを `config.ini` の `[KEYS]` の `edit_selection` で変更できるようにした
- 何も選択していない場合は、smart モードの通常の口述として処理する
- 選択範囲が UTF-8 で 64KB を超える場合は、API を呼ばずにエラーを通知する
- 書き直した結果にも、句読点の設定と置換辞書による整形を適用する

## [1.0.2] - 2026-09-03

### 追加
- 置換辞書の動的再読み込み機能を実装（起動中に編集内容を即座に反映、再起動不要）
- 置換辞書編集時のコールバック機能を追加し、UI更新を自動化
- テキスト整形パイプラインを統一し、処理順序を明確化（空白除去→置換→句読点処理）

### 変更
- テキスト置換処理を ClipboardManager から TranscriptionHandler に移動し、アーキテクチャを改善
- 置換辞書と句読点処理を TranscriptionHandler に統合し、テキスト整形の一元管理を実現
- Application クラスから ClipboardManager への置換辞書引数を削除

## [1.0.1] - 2026-09-02

### 追加
- 文字起こしモード（verbatim/smart）の正規化とバリデーション機能を実装
- デフォルト値の定数化（`DEFAULT_GEMINI_MODE`, `DEFAULT_GEMINI_MODEL`）で設定の一元管理を強化
- 設定ファイル読み込みのテストケースを追加

### 変更
- `env_loader.py`: config.ini のパス取得を `get_config_path()` 関数を使用するように変更
- `text_transformer.py`: 日本語空白処理関数を `remove_ja_en_spaces()` から `remove_ja_spaces()` にリネーム・改善し、連続する空白の処理を最適化
- `app_config.py`: gemini_mode のセッターにバリデーション処理を追加し、無効な設定値の検出・拒否を強化

## [1.0.0] - 2026-08-31
- 初版リリース
