# Flect Linux版 エンジン CLI 仕様書

- 作成日: 2026-12-02
- 対象: `engine/flect_engine/cli.py`（現行 v0.1.0、2026-12-01 時点の実装）
- 位置づけ: DESIGN.md §7 の次工程「エンジン層の CLI 仕様を先に固定する」の成果物。現行実装を棚卸しし、実物に存在する形を正として仕様を定める。本ランではコード・既存文書は変更しない。

---

## 1. 現行 CLI の棚卸し

### 1.1 呼び出しと全体規則

- 実行形式: `python3.14 -m flect_engine.cli <command> [args]`（エントリポイントスクリプトは無い。`prog="flect-engine"` がヘルプ上の名前）。
- サブコマンド方式（`argparse` の `add_subparsers`）。`cmd` 指定は必須（`required=True`）。
- 各コマンドは処理結果のパス（出力ファイルまたは出力ディレクトリ）を **1 行 1 件、stdout** に出力する。複数入力は入力順に各行出力。
- 出力形式が例外的なコマンドは下表の「出力」欄に個別記載。
- **進捗出力は現行では存在しない**（進捗の表示は未実装）。
- エラーは `error: <message>` を **stderr** に 1 行出力して終了コード 1 で返す（ただし §2.2 のとおり外部ツールの非ゼロ終了はこの限りでない）。

### 1.2 コマンド一覧（36 コマンド）

位置引数 `files` は `nargs="+"`（1 個以上）。全コマンドで位置引数名は `files` に統一（`folder-analyze` の旧名 `folders` は 2026-12-02 に `files` へ統一済み。§3 差分 9 参照）。

| # | コマンド | 位置引数 | オプション | stdout 出力 | stderr 出力 |
|---|---|---|---|---|---|
| 1 | `inspect` | `files` | — | `パス: 検出形式 (サイズ bytes)`（拡張子不一致時は `  <-- extension mismatch` を付加） | — |
| 2 | `img-convert` | `files` | `--to`（必須、拡張子。choices あり: `.png`/`.jpg`/`.jpeg`/`.webp`/`.gif`/`.ico`/`.bmp`） | 出力パス | — |
| 3 | `img-resize` | `files` | `--percent F` / `--width N` / `--height N` | 出力パス | — |
| 4 | `img-rotate` | `files` | `--degrees F`（必須） | 出力パス | — |
| 5 | `img-strip` | `files` | — | 出力パス | — |
| 6 | `img-compress` | `files` | `--to-size`（必須、`500KB`/`10MB` 形式） | 出力パス | — |
| 7 | `img-bgremove` | `files` | `--tolerance N`（既定 32） | 出力パス | — |
| 8 | `data-convert` | `files` | `--to {json,csv,xml,html,md}`（必須、choices あり） | 出力パス | — |
| 9 | `media-convert` | `files` | `--to`（必須、拡張子） | 出力パス | — |
| 10 | `media-compress` | `files` | `--to-size`（必須） | 出力パス | — |
| 11 | `media-audio` | `files` | `--to`（既定 `.mp3`） | 出力パス | — |
| 12 | `media-frame` | `files` | `--at F`（既定 0.0） | 出力パス | — |
| 13 | `media-trim` | `files` | `--start F`（必須）/ `--end F` / `--accurate` | 出力パス | — |
| 14 | `text-encoding` | `files` | `--to`（必須、エンコーディング名。choices あり: `utf-8`/`utf-8-bom`/`utf-16`/`shift_jis`/`sjis`） | 出力パス | — |
| 15 | `text-eol` | `files` | `--style {crlf,lf}`（必須、choices あり） | 出力パス | — |
| 16 | `json-format` | `files` | `--sort-keys` | 出力パス | — |
| 17 | `archive-extract` | `files` | — | 出力ディレクトリ | — |
| 18 | `archive-compress` | `files` | `--format`（既定 `zip`） | 出力パス | — |
| 19 | `folder-tree` | `files` | — | ツリー文字列（複数行） | — |
| 20 | `folder-empty` | `files` | `--yes` | 削除対象ディレクトリのパス | dry-run 時に `(dry-run; pass --yes to trash)` |
| 21 | `folder-dupes` | `files` | — | 重複グループ（`A = B = C` 形式） | — |
| 22 | `config-show` | — | — | 設定 JSON | — |
| 23 | `pdf-merge` | `files` | — | 出力パス | — |
| 24 | `pdf-split` | `files` | — | ページ毎の出力パス | — |
| 25 | `pdf-text` | `files` | — | 出力パス | — |
| 26 | `pdf-from-images` | `files` | — | 出力パス | — |
| 27 | `folder-rename` | `files` | `--prefix` / `--suffix` / `--numbering` / `--pattern` / `--replacement` / `--yes`（`--execute` は `--yes` の旧エイリアス） | `old -> new`（計画） | dry-run 時に `(dry-run; pass --yes to apply)` |
| 28 | `folder-dedupe-trash` | `files` | `--yes` | 件数行（`N duplicate file(s) in M group(s) would be trashed`）＋実行時はごみ箱送りしたパス | dry-run 時に `(dry-run; pass --yes to trash)` |
| 29 | `media-rotate` | `files` | `--deg {90,180,270}`（必須、choices あり） | 出力パス | — |
| 30 | `media-resize` | `files` | `--width N` / `--height N` / `--scale F` | 出力パス | — |
| 31 | `img-ocr` | `files` | `--lang L` | 出力パス | — |
| 32 | `media-subs` | `files` | `--index N`（既定 0） | 出力パス | — |
| 33 | `folder-analyze` | `files` | — | 分析結果 JSON | — |
| 34 | `img-ico` | `files` | — | 出力パス | — |
| 35 | `img-exif` | `files` | — | EXIF JSON | — |
| 36 | `img-svg` | `files` | `--width N` | 出力パス | — |

### 1.3 モジュール別の例外の投げ方（実物から）

| モジュール | 投げる例外 | 主な条件 |
|---|---|---|
| `naming.py` | —（例外なし） | 衝突回避は ` (2)` 接尾辞で解決 |
| `inspect_op.py` | —（例外なし） | 不明形式は `unknown binary` / `text (UTF-8)` として返す |
| `image.py` | `ValueError` | 非対応出力形式（`_save`）、引数不足（`resize` で幅高さ指定が無い場合） |
| | `RuntimeError` | `tesseract` / `rsvg-convert` 不在 |
| | `CalledProcessError` | `tesseract` / `rsvg-convert` の非ゼロ終了 |
| `media.py` | `RuntimeError` | `ffmpeg` / `ffprobe` 不在 |
| | `ValueError` | 回転角度が 90/180/270 以外、resize の引数混在・不足、字幕ストリーム不在・index 範囲外 |
| | `CalledProcessError` | `ffmpeg` / `ffprobe` の非ゼロ終了（`check=True`） |
| `archive.py` | `ValueError` | 非対応アーカイブ形式 |
| | `RuntimeError` | `7z` 不在（7z/RAR の圧縮・展開時） |
| | `CalledProcessError` | `7z` の非ゼロ終了 |
| `folder.py` | `ValueError` | `execute_rename` の移動元不在・移動先重複 |
| | `OSError` | rename 失敗（`execute_rename` でロールバック後に再送出） |
| `text.py` | `ValueError` | 非対応エンコーディング・改行スタイル、JSON パース失敗 |
| `datafmt.py` | `ValueError` | 非対応入出力形式、JSON→CSV が配列でない、XML 要素名にできないキー |
| `pdf.py` | `ValueError` | `merge_pdfs` / `images_to_pdf` の入力空 |
| `settings.py` | —（例外なし） | ファイル無し・壊れ JSON は既定値 |

CLI 側（`main()`）で捕捉しているのは `ValueError` / `RuntimeError` / `OSError` の 3 種のみ。`subprocess.CalledProcessError`（`SubprocessError` 系）はこの 3 種のいずれでもないため捕捉されない（§2.2、§3 差分参照）。

---

## 2. 仕様

### 2.1 コマンド命名規則と引数形式

- サブコマンドは **`<ドメイン>-<動作>`** のケバブケース。
  - ドメイン: `inspect` / `img` / `data` / `media` / `text` / `archive` / `folder` / `config` / `pdf`。
  - 動作: `convert` / `resize` / `rotate` / `compress` / `extract` / `merge` / `split` / `analyze` / `tree` など。
  - 既存例外: `json-format`（ドメインは `text` だがコマンド名は `json-format`）。**新規コマンドは本規則に従う。既存名は後方互換のため改名しない。**
- 位置引数は入力ファイル群を `files`（`nargs="+"`）で受ける。全コマンドで位置引数名は `files`（`folder-analyze` の旧名 `folders` は 2026-12-02 に統一済み）。
- オプションは GNU スタイル `--flag value`。真偽値は `--flag`（`action="store_true"`、値を取らない）。
- 削除系・破壊的コマンドの実行フラグは `--yes` に統一（`folder-empty` / `folder-rename` / `folder-dedupe-trash`）。`folder-rename` の旧フラグ `--execute` は `--yes` の非表示エイリアスとして後方互換を維持する。
- サイズ指定は `500KB` / `10MB` 形式（大文字小文字・空白は無視。`_parse_size` が KB=1024、MB=1024² で解釈）。
- `--to` の意味はコマンド毎に異なり 2 用法が混在するが、仕様上は各コマンドの個別定義とする:
  - 拡張子（`img-convert` / `media-convert` / `media-audio`。先頭 `.` の有無はどちらも受理）。
  - 形式名（`data-convert`: `json|csv|xml|html|md`、`text-encoding`: エンコーディング名）。

### 2.2 終了コード

| コード | 意味 | 現行実装での対応 |
|---|---|---|
| 0 | 成功 | 全コマンド正常時 |
| 1 | 変換失敗（入力が処理できない、変換内容の制約違反、ファイル I/O 失敗、外部ツールの非ゼロ終了） | `ValueError` / `RuntimeError` / `OSError` / `subprocess.CalledProcessError` を捕捉し `error: …` を stderr へ |
| 2 | 入力エラー（サブコマンド無し、必須引数不足、不正な値・未知フラグ） | `argparse` の既定 |
| 3 | 環境不足（外部ツール不在: `ffmpeg` / `ffprobe` / `tesseract` / `rsvg-convert` / `7z`） | `ToolMissingError` を捕捉し `error: …` を stderr へ（2026-12-02 実装） |

> コード 3 は 2026-12-02 に実装済み。`ToolMissingError`（`RuntimeError` のサブクラス）のみが 3 を返す。変換失敗の `RuntimeError` は他に存在しないため、環境不足と変換失敗は区別できる。終了コード 2 は `argparse` の既定（`SystemExit`）に委ねる。

### 2.3 出力形式

- **通常出力（stdout）**: 処理結果のパスを 1 行 1 件。複数入力は入力順。パスは絶対・相対を問わず「引数で渡した形」のまま（`Path` の文字列化）。
- **例外的な stdout**:
  - `inspect`: `パス: 検出形式 (サイズ bytes)`（不一致時 `  <-- extension mismatch` 付加）。
  - `folder-tree`: ツリーの複数行文字列を 1 回の `print` で出力。
  - `folder-dupes`: 重複グループ毎に `A = B = C`（`" = ".join`）。
  - `folder-empty`: 削除対象ディレクトリのパス（`--yes` 実行時はごみ箱送り。dry-run 時は対象パス＋ stderr に注意文）。
  - `folder-rename`: 計画 `old -> new` を各行。
  - `folder-dedupe-trash`: 件数行（＋実行時はごみ箱送りパス）。
- **エラー文（stderr）**: `error: <message>` を 1 行。
- **dry-run 通知（stderr）**: `(dry-run; pass --yes to trash)`（`folder-empty`） / `(dry-run; pass --yes to apply)`（`folder-rename`） / `(dry-run; pass --yes to trash)`（`folder-dedupe-trash`）。
- **JSON を stdout に出すコマンド**: `config-show`（設定 dict）、`img-exif`（`{タグ名: str(値)}`）、`folder-analyze`（`{total_bytes, file_count, dir_count, by_extension}`）。
  - 共通形式: `json.dumps(..., ensure_ascii=False, indent=2)`、末尾改行は `print` が付与（JSON 文字列自体に末尾改行は含めない）。
  - `data-convert` は JSON を **stdout に出さず**、ファイルへ書き出す（`ensure_ascii=False, indent=2` ＋末尾改行）。
- **進捗出力**: 現行では存在しない（エンジン側に進捗実装は無く、§3 差分 7 の受け口仕様に従い将来実装する）。仕様としては「進捗は stderr、完了パスは stdout」の分離を原則とする。受け口（形式・出力先・粒度）は下記 §2.5 で定める。

### 2.4 「元ファイルを壊さない／成功時のみ最終名へ寄せる」原則の現れ方

現行実装でこの原則がどのように表れているかを固定する。

1. **元ファイルは変更しない**: 全コマンドが入力は読み取り専用で開き、出力は常に別パス。テスト 4 ファイルで元ファイルの SHA-256 不変を確認済み。
2. **出力は元ファイルの隣に作成**: `naming.unique_output_path(src, …)` が元ファイルと同じディレクトリの出力パスを返す。
3. **同名衝突は ` (2)` 接尾辞**: `unique_output_path` が既存ファイル・元ファイル自身を避け、` (2)` → ` (3)` → … の連番を付ける（本家 Flect の仕様踏襲）。
4. **削除系は既定で dry-run**: `folder-empty`（`--yes`）、`folder-rename`（`--yes`）、`folder-dedupe-trash`（`--yes`）は、実行フラグ無しでは表示のみ。
5. **「一時ファイル経由で成功時だけ最終名へ寄せる」は実装済み**: 全コマンドのファイル・ディレクトリ出力を `atomic.py` の `atomic_file`（一時名 → 成功時 `Path.replace`）／`atomic_dir`（一時ディレクトリ → 成功時 rename）経由に統一（2026-12-02 実装、§3 差分 2）。失敗時は一時成果物を消し、最終名に触れない。
6. **ごみ箱の置き場**: 削除系（`folder-empty` / `folder-dedupe-trash`）は `folder.trash_path` 経由でごみ箱へ移動する。Linux は freedesktop XDG Trash（`$XDG_DATA_HOME/Trash/files`、無ければ `~/.local/share/Trash/files`、`../info` に `.trashinfo` を書く）。macOS は `~/.Trash`（フラット、`.trashinfo` なし）。`XDG_DATA_HOME` を設定すると常に XDG レイアウトになるため、テストはこれを一時ディレクトリに向けて隔離する。恒久削除の経路は設けない（既定・フラグとも、ごみ箱送りのみ）。

### 2.5 進捗出力の受け口仕様（将来の統合層向け・現行は未実装）

エンジン側に進捗実装は足さず、統合層（Nautilus 通知・進捗ダイアログ）が将来どう受け取るかを先に定める。

- **出力先**: 進捗は **stderr** にのみ出す。stdout は完了パス（1 行 1 件）専用のまま保ち、進捗行を混ぜない。
- **形式**: 1 行 1 イベントの **JSON**（`json.dumps(..., ensure_ascii=False)`、末尾改行）。フィールドは最低限 `{"event": "<name>", "done": N, "total": N}` とし、`event` は `start` / `progress` / `done` のいずれか。`total` は確定時のみ含める（未確定なら省略可）。
- **粒度**: 入力 1 ファイルの処理完了ごとに `progress` を 1 回（複数入力時）。単一入力の内部段階（例: 圧縮の品質ラダー再試行）は出さない。`total` は入力ファイル数。
- **互換性**: 既存の利用者・テストは stderr を「`error:` か dry-run 通知のみ」とみなすため、進捗は将来この受け口仕様を実装する時点で初めて有効化する（現行では一切出力しない）。

---

## 3. 差分リスト（固定仕様 vs 現行実装）

重要度: 高 = 安全性・信頼性に直結、中 = 一貫性・使い勝手、低 = 表記・体裁。

### 高

1. **外部ツールの非ゼロ終了が捕捉されない**（`cli.py` の `except (ValueError, RuntimeError, OSError)`）。
   - `subprocess.CalledProcessError` はこの 3 種のサブクラスでないため、`ffmpeg` / `ffprobe` / `tesseract` / `rsvg-convert` / `7z` が非ゼロ終了すると **スタックトレースがそのまま stderr に出て**、`error: …` の形式にならない。
   - 実証: `media-convert /tmp/flect_bogus.txt --to mp4` → `CalledProcessError` のトレースバックが表示、終了コード 1。
   - 対策案: `CalledProcessError` を捕捉し `error: …` に変換、または `SubprocessError` を捕捉対象に追加。

2. **「一時ファイル経由で成功時のみ最終名へ寄せる」が未実装**。
   - 変換失敗時に中途半端な出力が最終名に残り得る（`ffmpeg -y` の途中終了、`archive.extract` の途中ディレクトリ、`media.compress_to_size` の再試行で最終パスを上書き、等）。
   - 対策案: 出力を一時名（例: `.<stem>.<ext>.flect-tmp`）に書き、成功後に `unique_output_path` の最終名へ `rename`。

### 中

3. **`folder-rename` に `--yes` が定義されているが未使用**。実行は `--execute` のみが効く（`cli.py` では `--yes` をパースするがハンドラが読まない）。死んだフラグ。
   - **対応済み（2026-12-02）**: `--yes` を実行フラグとして機能させ（ハンドラが `args.yes` を読む）、`--execute` は `--yes` の非表示エイリアス（`argparse.SUPPRESS`）として後方互換を維持。ヘルプには `--yes` のみ表示。

4. **削除系の実行フラグ名が不統一**。`folder-empty` / `folder-dedupe-trash` は `--yes`、`folder-rename` は `--execute`。
   - **対応済み（2026-12-02）**: 実行フラグを `--yes` に統一。`--execute` はエイリアスとして残す（旧名をいきなり消さない）。

5. **`folder-empty` は恒久削除で、ごみ箱へ移動しない**（`d.rmdir()`）。DESIGN.md §1 の「削除系は既定でごみ箱へ」と矛盾。`folder-dedupe-trash` はごみ箱（`trash_path`）を使っている。
   - **対応済み（2026-12-02）**: `folder-empty` の `--yes` 実行を `folder.trash_path` 経由のごみ箱送りに変更。`trash_path` はファイルに加えディレクトリも扱えるようプラットフォーム対応（Linux は XDG Trash、macOS は `~/.Trash`）。恒久削除の経路は残していない（既定・フラグともごみ箱送りのみ。§2.4 項目 6）。

6. **環境不足（外部ツール不在）が終了コード 1 に丸められる**。§2.2 でコード 3 を定めるなら、`RuntimeError("… is not installed")` を 3 に割り当てる区別が要る。
   - **対応済み（2026-12-01 以前・前回ラン）**: `ToolMissingError` 導入によりコード 3 で区別。変換失敗の `RuntimeError` は他に存在しないため、仕様どおり区別できている。

7. **進捗出力が無い**。§2.3 のとおり進捗は未実装。統合層（Nautilus 通知・進捗ダイアログ）が進捗を要する場合の受け口が未定義。
   - **対応済み（仕様側・2026-12-02）**: 「未実装」を正として維持。エンジン側に進捗実装は足さず、受け口仕様（形式・出力先・粒度）を §2.5 に追記。

### 低

8. **`--to` に `choices` が無いコマンドがある**（`img-convert` / `media-convert` / `media-audio` / `text-encoding`）。不正値が argparse でなくモジュール層（`ValueError` 等）で弾かれるため、エラーになる箇所がコマンド毎に異なる。
   - **対応済み（2026-12-02）**: `img-convert` は `image._FORMAT_BY_EXT`、`text-encoding` は `text._ENCODINGS` から `choices` を生成（不正値は終了コード 2 で argparse が弾く）。`media-convert` / `media-audio` は ffmpeg が対応する出力形式が無制限（コンテナ＋エンコーダの組合せ）のため `choices` を付さず現状維持（理由は §3 末尾の補足）。

9. **`folder-analyze` の位置引数名が `folders`** で他（`files`）と不統一。ヘルプ表示・拡張時の統一の観点で `files` に揃えるのが望ましい。
   - **対応済み（2026-12-02）**: 位置引数名を `files` に統一。呼び出し方法は変わらない（位置引数 `nargs="+"`）。

10. **終了コード表がコード・文書のどこにも明文化されていない**。本仕様 §2.2 が初の明文化（argparse の 2 を除き実装は暗黙）。
    - **対応済み（2026-12-02）**: §2.2 の表が実装（0/1/2/3）と一致することを確認した上で、利用者向けの終了コード表を `README.md` に追記。

### 補足（現状維持の根拠）

- **`media-convert` / `media-audio` の `--to` に `choices` を付けない理由**: これらは ffmpeg に渡す出力形式（拡張子）で、対応コンテナとエンコーダの組合せは環境の ffmpeg ビルドに依存し、`mp4`/`mkv`/`webm`/`mp3`/`flac`/`wav` 等に閉じない。固定集合では利用者を不必要に縛るため、`choices` は付さず、不正値はモジュール層（ffmpeg 非ゼロ終了 → 終了コード 1、`error: …`）で弾く。一方 `img-convert`（Pillow の対応形式が `_FORMAT_BY_EXT` に固定）と `text-encoding`（codecs の対応名が `_ENCODINGS` に固定）は固定集合なので `choices` を付けた。

---

## 4. テスト再確認結果

2026-12-02 に現行テスト 4 ファイルをそのまま実行した結果（変更なし、コマンドのみ再実行）。

実行環境: `/opt/homebrew/bin/python3.14`、カレント `~/flect-linux/engine`、`export PATH=/opt/homebrew/bin:$PATH`。

| テストファイル | 合格数 | 出力末尾 |
|---|---|---|
| `tests/run_tests.py` | 24 | `ALL 24 CHECKS PASSED` |
| `tests/run_tests_datafmt.py` | 24 | `ALL 24 CHECKS PASSED` |
| `tests/run_tests_ext2.py` | 23 | `ALL 23 CHECKS PASSED` |
| `tests/run_tests_ext3.py` | 29 | `ALL 29 CHECKS PASSED` |
| **合計** | **100** | 全合格、終了コード 0 |

補足（実測）:
- `subprocess.CalledProcessError` は `OSError` / `RuntimeError` / `ValueError` のいずれのサブクラスでもない（`issubclass(...)` が全て False）。§3 差分 1 の根拠。
- サブコマンド無しの起動は argparse が `error: the following arguments are required: cmd` を出し終了コード 2。
