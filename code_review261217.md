# コードレビュー 2026-12-17

対象: VoiceTrans v1.1.2 のアプリケーションコード全体 (`main.py`, `app/`, `service/`, `external_service/`, `utils/`, `build.py`)
観点: 可読性・メンテナンス性・KISS

---

## 総評

構成はおおむね良い。依存関係は `Application.run()` で組み立てていて、テキスト整形は純粋関数に分けてあり、設定は `AppConfig` にまとめてある。読みにくさの主な原因は次の4つ。

1. **防御的なコードが多すぎる。** 起こり得ない例外の `try/except`、同じ `is_ui_valid()` の二重チェック、ログを出すだけで何もしない分岐などがロジックを埋もれさせている。
2. **デッドコードが残っている。** どこからも呼ばれないメソッドや、常に `True` を返す関数がある。
3. **同じ状態を複数の場所で持っている。** 句読点設定が3か所にあり、処理スレッドは2クラスにまたがって管理されている。
4. **クリップボードを内部の連絡手段にしている。** 音声ファイルのパスをクリップボードで受け渡すため、ユーザーのクリップボードが書き換わる。

優先度は **高** 不具合や誤解を招く挙動、**中** 保守性への影響が大きいもの、**低** 細かな整理、の3段階。

---

## 高優先度

### H1. `AudioFileManager.save_audio` が保存のたびに PyAudio を作って解放しない

`service/audio_file_manager.py:30`

```python
wf.setsampwidth(pyaudio.PyAudio().get_sample_size(pyaudio.paInt16))
```

サンプル幅を取るためだけに `PyAudio()` を作り、`terminate()` を呼んでいない。録音のたびに PortAudio が初期化され、そのまま残る。
`external_service/gemini_transcribe_api.py` に `SAMPLE_WIDTH_BYTES = 2` がすでにあるので、それを使うか、モジュール関数の `pyaudio.get_sample_size(pyaudio.paInt16)` に置き換える。

さらに、WAV を書く処理は `_pcm_to_wav` と重複している。`_pcm_to_wav` で作ったバイト列をそのままファイルに書けば一本化できる。

### H2. 音声ファイルのパスをクリップボード経由で渡している

`app/ui_components.py:152-154, 175-177` → `service/recording_lifecycle.py:223`

```python
self.master.clipboard_clear()
self.master.clipboard_append(latest_file)
self.master.event_generate('<<LoadAudioFile>>')
...
file_path = self.master.clipboard_get()
```

- ユーザーがコピーしていた内容が、ファイルパスで上書きされる。
- 仮想イベント・クリップボード・`clipboard_get` の3段を経由するため、処理の流れを追いにくい。

`UIComponents` に `load_audio_file: Callable[[str], None]` を渡し、`recording_lifecycle.handle_audio_file(file_path)` を直接呼ぶ。これで `<<LoadAudioFile>>` の bind と `event` 引数も不要になる。

### H3. 音声ファイルの文字起こしが UI スレッドで API を呼んでいる

`service/recording_lifecycle.py:230` → `service/transcription_handler.py:112`

`handle_audio_file` は Tk のイベントハンドラから同期的に Gemini API を呼ぶため、応答が返るまでウィンドウが固まる。ステータスを「音声ファイル処理中...」に変えても、`finally` ですぐ元に戻るうえ、描画の機会もないので表示されない。
録音時と同じく `processing_thread` で実行し、結果は `ui_processor.schedule_callback` で返すようにそろえる。`transcribe_frames` と同じ経路になるので、コードも減る。

### H4. 自動停止のあとアプリが終了し、文字起こしの結果が失われる可能性がある

`service/recording_timer.py:61-66`

```python
self.show_notification('自動停止', 'アプリケーションを終了します')
self.on_auto_stop()
if self.ui_processor.is_ui_valid():
    self.master.after(1000, self.master.quit)
```

`on_auto_stop` で文字起こしスレッドを開始した1秒後に `quit` する。`cleanup()` は最大5秒スレッドを待つが、その前に `ui_processor.shutdown()` が呼ばれる。そのため `schedule_callback(on_complete, ...)` が無視され、**60秒話した内容が貼り付けられずに終わる**。
アプリを終了するのが意図した仕様かどうか確認したい。録音を止めるだけでよければ、`master.quit` の予約を削除するだけで直る。

### H5. `ClipboardManager._clipboard_lock` が排他になっていない

`service/clipboard_manager.py:21, 54, 82`

ロックを取るのは `capture_selection` と `emergency_recovery` だけで、実際にクリップボードを書き換える `_paste_in_thread` は取っていない。ロックがあることで、排他されているように見えてしまう。
ペーストの処理にもロックを掛けるか、ロックを削除する。音声編集の取得とペーストは時間的に重ならないので、削除で十分。

### H6. デバッグログの設定が機能していない

`utils/log_rotation.py:94-127`

`setup_debug_logging` は `logging.getLogger('debug')` にハンドラを付けるが、コードの中にそのロガーを使う箇所がない。`logging.debug(...)` はルートロガーに出力され、ルートのレベルが INFO なので捨てられる。`debug_mode = True` にしても `debug.log` には何も書かれない。
ルートロガーのレベルを DEBUG にしてファイルハンドラを追加するか、`log_level = DEBUG` の設定にまとめて `setup_debug_logging` を削除する。

---

## 中優先度

### M1. デッドコードの削除

呼び出し元がない、または意味のないコード。テストだけが参照しているものは、テストもあわせて削除する。

| 場所 | 内容 |
|---|---|
| `service/paste_backend.py:89-95` | `is_paste_available()` は `try: return True` なので常に `True` |
| `app/notification_manager.py:34-61` | `show_error_message`, `show_status_message`, `_update_status_label`。`status_label` という名前の子ウィジェットはないので、動いても何もしない。`self.config` もこれらでしか使っていない |
| `service/transcription_handler.py:142-148` | `wait_for_processing`。M5 で使い道がある |
| `service/transcription_handler.py:42-43` | `transcribe_audio_func` / `transcribe_pcm_func` はテストからも差し替えられていない。モジュール関数を直接呼べばよい |
| `utils/log_rotation.py:130-155` | `get_log_info` |
| `utils/app_config.py:122-128`, `app/main_window.py:74` | `use_comma` は書き込むだけで読まれていない |
| `app/ui_components.py:21, 122` | `self.callbacks` は保存するだけで参照されない |
| `app/ui_queue_processor.py:63-65` | `is_shutting_down` プロパティは本体から使われていない |
| `external_service/gemini_transcribe_api.py:191-198` | `transcribe_pcm` の `config` 引数は使われていない。`transcribe_audio` もそれを渡すだけ |

### M2. `UIComponents` へのコールバックの渡し方が回りくどい

`app/main_window.py:28-43`, `app/ui_components.py:22-25, 121-128`

同じ辞書を2回組み立てて `update_callbacks` で差し替えている。理由は `reload_audio` が `ui_components` 自身のメソッドだからだが、`reload_audio` は `UIComponents` 内で `self.reload_latest_audio` を直接参照しているので、辞書の値は使われていない。
文字列キーの辞書をやめて、必要な callable を名前付きの引数で受け取れば、`update_callbacks` と `.get(..., lambda: None)` の既定値が不要になる。型ヒントも効く。

```python
class UIComponents:
    def __init__(self, master, config, *, toggle_recording: Callable[[], None],
                 toggle_punctuation: Callable[[], None], change_mode: Callable[[str], None],
                 reload_replacements: Callable[[], None], load_audio_file: Callable[[str], None]) -> None:
```

`RecordingLifecycle._ui_callbacks` も同じで、`'update_status_label'` のような文字列キーではなく属性で持つ。配線の前に呼ばれると `KeyError` になるので、属性の初期値を `lambda *_: None` にするか、生成の順番を見直す。

### M3. 待機中のステータス文言が5か所に重複している

`f'{self.config.toggle_recording_key}キーで音声入力開始/停止'` が `recording_lifecycle.py` の74, 209, 239行、`ui_components.py:117`、`notification_manager.py:42` にある。
`RecordingLifecycle` に `_reset_status()` のようなメソッドを1つ作ってまとめる。`notification_manager` の分は M1 で削除される。

### M4. エラーハンドラが2段になっている

`service/recording_lifecycle.py:68-90`

`_safe_error_handler` は `is_ui_valid()` を確認してから `_handle_error` を呼び、`_handle_error` も同じ確認をもう一度行う。どちらも全体を `try/except` で包んでいる。1つのメソッドにまとめる。

```python
def _handle_error(self, error_msg: str) -> None:
    logging.error(error_msg)
    if not self.ui_processor.is_ui_valid():
        return
    if self.recorder.is_recording:
        self.recorder.stop_recording()
    self.show_notification('エラー', error_msg)
    self._reset_status()
    self._update_record_button(False)
```

### M5. 処理スレッドの管理が2クラスに分かれている

- `TranscriptionHandler.processing_thread` を `RecordingLifecycle` が外から代入し、`None` に戻している (`recording_lifecycle.py:186, 211`)。
- `cleanup` で `sleep(0.1)` を50回繰り返す待機ループ (`recording_lifecycle.py:266-273`) は `wait_for_processing` と同じ処理。しかも「強制終了されました」とログに出すが、実際にはスレッドを止めていない。

スレッドの開始を `TranscriptionHandler.start(frames, sample_rate, source_text, ...)` にまとめ、`RecordingLifecycle` からはハンドラのメソッドだけを呼ぶ。`cleanup` は `if not self.transcription_handler.wait_for_processing(5.0): logging.warning(...)` の1行で済む。

### M6. 句読点の設定を3か所で持っている

`AppConfig.use_punctuation`、`RecordingLifecycle._use_punctuation`、`TranscriptionHandler.use_punctuation` の3か所で、プロパティの setter を通して同期している。
`TranscriptionHandler.transform_text` が `self.config.use_punctuation` を直接読むようにすれば、残りの2か所とプロパティは不要になる。`toggle_punctuation` は config を書き換えて保存するだけになる。モードの切り替えも同じで、`client.mode` と `config.gemini_mode` の二重管理をやめられる。

### M7. `KeyboardHandler` に同じ形のハンドラが5つある

`service/keyboard_handler.py:64-92`

違いはコールバックとログの文言だけ。`after()` に渡す汎用ラッパーを1つにすれば、40行ほどが数行になる。

```python
def _schedule(self, callback: Callable[[], None]) -> Callable[[], None]:
    return lambda: self.master.after(0, callback)

bindings = [
    (self.config.toggle_recording_key, self._toggle_recording),
    ...
]
hotkeys = {_to_pynput_hotkey(key): self._schedule(cb) for key, cb in bindings if key}
```

コンストラクタの5つの callable も型を `Callable[[], None]` にそろえる。

### M8. `AudioRecorder.start_recording` が例外を握りつぶす

`service/audio_recorder.py:31-42`

マイクを開けないとエラーをログに出すだけで、`is_recording = True` のまま戻る。その後 `record()` が `AttributeError` を送出し、`_safe_record` を経てエラー通知が出るまで、何が起きたのか分かりにくい。
`start_recording` が例外をそのまま送出するようにすれば、呼び出し元の `RecordingLifecycle.start_recording` でまとめて扱える。`record()` の `AttributeError` の分岐も不要になる。

### M9. 型ヒントの不足

- `TranscriptionHandler.__init__` の `client: Any` は `GeminiTranscribeClient` にする。
- `notification_callback: Callable`、`toggle_*_callback: Callable` など、引数の型がない `Callable` が多い。
- `utils/config_manager.py` の `get_config_path`, `save_config`、`utils/log_rotation.py` の各関数、`main.main`、`build.build_executable` に戻り値の型がない。規約では型ヒントが必須。

---

## 低優先度

### L1. 過剰な `try/except`

起こり得ない例外を捕まえているため、処理の本筋が読みにくい。

- `service/text_transformer.py:14-21` `str.replace` に `AttributeError` / `TypeError` / `Exception` の3段。引数は `str` なので不要。
- `service/text_transformer.py:76-92` `replace_text` 全体の `try`。さらに `if old in result` の確認と、置換の前後比較が重複している。次の形で足りる。
  ```python
  for old, new in replacements.items():
      text = text.replace(old, new)
  return text
  ```
- `service/paste_backend.py:54-61` `OSError` と `Exception` の分岐は処理が同じ。
- `app/ui_queue_processor.py:60` `except (tk.TclError, Exception)` は `Exception` だけで同じ。`_ui_lock` もメインスレッドからしか呼ばれないので不要。
- `app/notification_manager.py:34-38` `show_timed_message` が内部で例外を捕まえているのに、外側でも捕まえている。M1 で削除される。

### L2. 空のテキストを `error` で記録している

`service/text_transformer.py:68-70` 空の入力は正常に起こり得るので、`logging.error` は誤解を招く。呼び出し元で空を除いているなら、ログを出さずに `return text` でよい。

### L3. 置換辞書の行がカンマを含むと読み込めない

`service/text_transformer.py:36` `line.split(',')` は置換後の文字列にカンマがあると `ValueError` になり、その行が捨てられる。仕様どおりなら問題ないが、`split(',', 1)` にすれば許容できる。挙動が変わるので、採用するかは要判断。

### L4. ログディレクトリの解決処理が3回重複している

`utils/log_rotation.py:20-22, 106-108, 136-138` 共有関数 `_resolve_log_directory(config)` にまとめる。`config=None` のときに `load_config()` する分岐も、呼び出し元が常に config を渡しているので不要。
`raise Exception(f'...{e}')` は元の例外の型を失うので、少なくとも `from e` を付ける。

### L5. データディレクトリの解決処理が重複している

`utils/app_config.py:57-62` の `_default_replacements_path` は `os.path.join(self._default_data_dir(), 'replacements.txt')` と同じ。`replacements_file` と `gemini_custom_vocabulary_file` の相対パス解決も同じ形なので、`_resolve_data_path(configured)` にまとめる。

### L6. `_transcribe_wav` のモード表示が `_build_mode` の判定と重複している

`external_service/gemini_transcribe_api.py:153` `source_text is None` の判定を2か所で行っている。ログに `_build_transcription_config` の結果を出せば、判定は1か所で済む。

### L7. 選択範囲の上限が文言に直書きされている

`service/transcription_handler.py:61-62` の `'64KB以内で選択してください'` は `MAX_SOURCE_TEXT_BYTES` と独立している。`is_source_text_within_limit` を `ValueError` を送出する `validate_source_text()` に変え、文言も定数から作れば、上限を変えても文言がずれない。

### L8. 式文で if を書いている

`external_service/gemini_transcribe_api.py:229`

```python
logging.warning(error_msg) if '未指定' in str(error_msg) else logging.error(error_msg)
```

戻り値を捨てる三項演算子は読みにくい。メッセージの文字列で分岐するのも壊れやすい。すべて `logging.error` に統一するか、`validate_audio_file` の戻り値にログのレベルを含める。

### L9. `close_application` の細部

`app/main_window.py:88-109`

- `getattr(self, '_closed', False)` ではなく、`__init__` で `self._closed = False` を初期化する。
- `component and hasattr(component, 'cleanup')` は、3つとも必ず `cleanup` を持つので不要。
- `time.sleep(0.1)` は UI スレッドを止める。必要な理由がなければ削除する。
- 「閉じる」ボタンの `command=self.master.quit` は Esc キーの `close_application` と経路が違う。最終的には `main()` の `finally` で同じ後始末が走るが、どちらかにそろえたほうが分かりやすい。

### L10. `copy_selected_text` がユーザーのクリップボードを消す

`service/paste_backend.py:68` 音声編集のたびに、コピーしていた内容が失われる。仕様として許容するなら README に一言書く。戻したいなら、取得の前に `pyperclip.paste()` で退避して、貼り付けの後に戻す。

### L11. その他の細かな点

- `main.py` `logging.error(...)` と `traceback.format_exc()` の組み合わせは `logging.exception(...)` 1行で書ける。
- `app/error_handler.py:38` `error_log.txt` がカレントディレクトリに出力される。exe をショートカットから起動すると、出力先が予想しにくい。ログディレクトリにそろえる。
- `service/audio_recorder.py:23` `temp_dir` の作成は `AudioFileManager.save_audio` でも行っている。保存する側だけでよい。
- `utils/env_loader.py:12-16` `.env` を探すためだけに `config.ini` をもう一度読んでいる。`load_env_variables(app_dir_name)` で受け取れば二重読み込みが不要になる。
- `ClipboardManager.emergency_recovery` は起動時の動作確認にしか使われていない。名前と実態が違うので、`self_test` などに改名するか、`initialize` に統合する。
- `build.py` `print(f"...")` にプレースホルダがない。`subprocess.run` に `check=True` がないので、ビルドに失敗しても「successfully」と表示される。

---

## 進め方の提案

動作を変えずに行数を減らせるものから進めると安全。

1. M1 デッドコードの削除と L1 過剰な `try/except` の整理 → 検証: `uv run pytest tests/` と `uv run pyright` が通る
2. H1, H5, H6 の小さな修正 → 検証: 録音・保存・デバッグログを手動で確認する
3. M2, M3, M4, M7 のコールバックと重複の整理 → 検証: 全テストが通る
4. H2, H3, M5, M6 のスレッドと状態管理の見直し。変更が大きいので個別にコミットする → 検証: 録音、ファイル再読込、音声編集、終了の各操作を手動で確認する
5. H4 は仕様の確認を待ってから対応する
