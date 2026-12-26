# Flect for Linux

Windowsで右クリックからファイル変換ができる[Flect](https://github.com/Ko7ayuki/Flect)を、Linuxでも使いたくて作った再実装です。本家のコードを移植したものではなく、機能の考え方を参考にPythonで新規に書いています。作者の方にはLinux版を作ることについて承認をいただいています。

GNOMEのファイルマネージャー（Nautilus）の右クリックメニューから使えます。CLIとしても単体で動くので、ターミナルから変換だけ実行することもできます。

## できること

- 画像の形式変換、リサイズ、回転、圧縮、背景の透明化、ICO作成、EXIF確認、OCR
- テキストの改行コードや文字コードの変換、JSONの整形、CSV/XML/HTML/Markdownへの変換
- アーカイブの圧縮と展開
- PDFの結合、分割、テキスト抽出、画像からのPDF作成
- フォルダーの中身の確認、重複ファイルの検出、一括リネーム

変換しても元のファイルはそのまま残ります。結果は別名の新しいファイルとして出てきます。削除が絡む操作は、最初は確認だけ（dry-run）で、明示したときだけ実行されます。

## インストール

Releaseからwheelを取ってきて入れるのが楽です。

```sh
sha256sum -c SHA256SUMS
uv venv --offline --system-site-packages --python /usr/bin/python3 .venv
uv pip install --offline --no-deps --python .venv/bin/python flect_linux-0.1.0-py3-none-any.whl
.venv/bin/flect-engine --help
```

Nautilusの右クリックメニューを使う場合は、`python3-nautilus`などのシステムパッケージも必要です。詳しくは[nautilus-extension/README.md](nautilus-extension/README.md)を見てください。

## 注意点

- 出力先は元ファイルと同じフォルダーです
- 動画変換にはffmpeg、OCRにはtesseract、SVG変換にはrsvg-convert、PDF操作にはpypdfが必要です。足りないものがあるときは、エラーで何が足りないか出ます
- まだ初版なので、足りない機能や使いにくいところはあると思います。気づいたらIssueで教えてもらえると助かります

## 構成

- `engine/` — 変換処理の本体。CLIもここです
- `nautilus-extension/` — Nautilusの右クリックメニュー統合
- 設計メモは[DESIGN.md](DESIGN.md)、CLIの仕様は[CLI_SPEC.md](CLI_SPEC.md)にあります

## ライセンス

Apache License 2.0（全文は[LICENSE](LICENSE)）。本家Flectと同じライセンスです。
