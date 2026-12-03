# Flect for Linux エンジン拡張 開発報告（2026-12-01）

## 結論

既存テスト 24 項目＋新規テスト 24 項目、すべて合格。実装は完了。

## 実装した関数

### 新規 `engine/flect_engine/datafmt.py`

| 関数 | 内容 |
|---|---|
| `convert(src: Path, to_format: str) -> Path` | 入力形式は拡張子から判定（csv / json / xml / ini・cfg・conf）。出力は `naming.unique_output_path` で元ファイルの隣に作成 |

対応変換:
- CSV → JSON / XML / HTML / MD（1行目をヘッダーとして扱い、値はすべて文字列のまま）
- JSON → CSV / XML（JSON→CSV はオブジェクト配列のみ。それ以外は ValueError）
- XML → JSON（繰り返しタグは配列に、属性は `@attr` キーに格納。テキストのみの子要素は文字列に畳む）
- INI/CFG/CONF → JSON / XML（`configparser` 使用。セクション名がキー）

XML 要素名にできないキー（先頭が英字/`_` 以外、使用文字が英数字/`-`/`.`/`_` 以外など）は、キー名と理由を含む ValueError を投げる。JSON 出力は `ensure_ascii=False, indent=2` + 末尾改行。

### `image.py` に追加

- `remove_background_color(src, color=None, tolerance=32) -> Path`: RGBA で処理し、キー色（`color=None` なら左上ピクセル）との RGB ユークリッド距離が tolerance 以下のピクセルを完全透明化。出力は常に PNG、stem に `_transparent`。キー色は RGB 3成分のみ比較（既存の透明ピクセルは RGB が一致すれば消える）

### `media.py` に追加

- `compress_to_size(src, target_bytes) -> Path`: ffprobe で長さを取得し、目標ビットレート = `target_bytes * 8 / 秒数` から音声 128kbps を差し引いた値を映像ビットレートに設定して libx264 + AAC で再エンコード。目標超過時は解像度 0.75 倍（奇数は偶数に丸め）で再試行、最大 3 回。それでも超えたら最後の結果をそのまま返す（例外にしない）。stem に `_compressed`、出力は .mp4 固定

### `cli.py` に追加したコマンド

- `data-convert <files...> --to {json,csv,xml,html,md}`
- `img-bgremove <files...> [--tolerance N]`
- `media-compress <files...> --to-size <500KB|10MB 形式>`

サイズ表記パース（`500KB`/`10MB`）は既存 `img-compress` から `_parse_size()` ヘルパーに切り出して 3 箇所で共有（`img-compress` の挙動は不変）。

## 変更ファイル一覧

- 新規: `engine/flect_engine/datafmt.py`、`engine/tests/run_tests_datafmt.py`
- 編集: `engine/flect_engine/image.py`（関数追加のみ）、`engine/flect_engine/media.py`（同）、`engine/flect_engine/cli.py`（サブコマンド追加 + `_parse_size` 切り出し）
- 変更禁止ファイル（naming.py / text.py / folder.py / archive.py / inspect_op.py / __init__.py / tests/run_tests.py / DESIGN.md / README.md）には触れていない

## テスト結果

実行コマンド（両方とも `/opt/homebrew/bin/python3.14`、`engine/` カレント）:

```
/opt/homebrew/bin/python3.14 tests/run_tests.py
/opt/homebrew/bin/python3.14 tests/run_tests_datafmt.py
```

結果:

```
ALL 24 CHECKS PASSED (fixtures in /var/folders/.../flect-test-…)
ALL 24 CHECKS PASSED (fixtures in /var/folders/.../flect-datafmt-test-…)
```

新規テストのカバー内容:
- CSV→JSON（中身一致・値が文字列のまま）、JSON→CSV 往復、CSV→XML/HTML/MD、XML→JSON（日本語・繰り返しタグ）、INI→JSON/XML
- JSON→CSV に配列でない入力 → ValueError、XML 要素名にできないキー → ValueError、許可外の変換（ini→csv）→ ValueError
- 背景透過: 単色背景＋中央に別色四角の画像で、隅が透明（alpha 0）・中央が不透明。明示 color + tolerance 指定も確認
- 動画圧縮: 4 秒のテスト動画（testsrc + sine）で目標 200KB 以下、長さ保持、映像ビットレートが予算内
- 元ファイルのハッシュ不変を datafmt / image / media の各モジュールで確認
- CLI スモーク: `data-convert --to md`、`media-compress --to-size 300KB`、`img-bgremove` を実行し出力パスを確認

## 未実施・判断に迷った点

1. **映像ビットレートの下限クランプ**: 目標サイズが極端に小さい（音声 128kbps を差し引くと負になる）場合、映像ビットレートは最低 8kbps にクランプしている。仕様書に下限の指定がなく、AAC の実働ビットレート（指定 128k でも 4 秒程度の動画では実測 105kbps 程度になる）のため、極小目標では 3 回試行後も目標を超えることがある。仕様どおり「最後の結果を返す」で実装。テストではクランプが効かない現実的な目標サイズ（200KB）を採用した
2. **AAC 実働ビットレート**: 音声は `-b:a 128k` 指定でもソースが短い/単音だとエンコーダがそれより小さく抑えることがある。映像に過剰に割らない（= ファイルが小さくなる方向）ため問題なしと判断
3. **compress_to_size の試行回数**: 「最大3回」を「最初の1回＋解像度縮小2回」の合計3回として実装。解像度縮小時にffprobeを再実行して長さを再取得している（scale 計算は元動画の解像度に scale 倍率を掛けるため）
4. **XML→JSON の表現**: 属性・繰り返しタグ・テキスト内容の格納規則（`@attr`、配列化、`#text`）は一般的な規約を採用したが、仕様書には規定がない。要素名が重複した場合の配列化のみ確認済み
5. **CSV→XML の構造**: 各行を `<root><row>…</row></root>` で包んでいる。ヘッダー名が要素名になる。こちらも仕様書に規定なし
6. **動画圧縮のビットレート検証テスト**: 実測ビットレートが指定値と完全一致しない（エンコーダの制約）ため、「予算以下」の検証に留めた
