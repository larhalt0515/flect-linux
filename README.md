# Flect for Linux（仮称）

右クリックだけでファイル変換・圧縮・サイズ変更などができるツール **Flect**（Windows Explorer 拡張）の、Linux ネイティブ再実装プロジェクト。

> 本プロジェクトは [Flect](https://github.com/Ko7ayuki/Flect)（作者: Konayukiw）の Linux 版フォーク募集に応じ、作者の承認を得て進める再実装です。本家のコードの移植ではなく、発想と機能構成を参考に Linux 向けに新規に実装します。

## 状態

準備フェーズ（設計中）。本格着手は 2026 年 12 月下旬の予定。

- 設計メモ: [DESIGN.md](DESIGN.md)
- 第一対象: GNOME / Nautilus
- 初版の方針: Python で実装して公開し、後からエンジンの要所を Rust へ移植する

## 構成（予定）

- `engine/` — 変換処理の本体（CLI としても単体で動く層）
- `nautilus-extension/` — Nautilus の右クリックメニュー統合

## 終了コード（エンジン CLI）

`flect-engine <command> ...` の終了コードは以下のとおり。詳細は [CLI_SPEC.md](CLI_SPEC.md) §2.2。

| コード | 意味 |
|---|---|
| 0 | 成功 |
| 1 | 変換失敗（入力が処理できない、変換内容の制約違反、ファイル I/O 失敗、外部ツールの非ゼロ終了） |
| 2 | 入力エラー（サブコマンド無し、必須引数不足、不正な値・未知フラグ） |
| 3 | 環境不足（外部ツール不在: `ffmpeg` / `ffprobe` / `tesseract` / `rsvg-convert` / `7z`） |

エラーは `error: <message>` の形式で **stderr** に 1 行出力する（コード 2 は argparse の既定出力）。

## ライセンス

Apache License 2.0（全文は [LICENSE](LICENSE)）。本家 Flect と同じライセンスです。
