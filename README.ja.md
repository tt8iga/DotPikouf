# DotPikouf 1.0 の使い方

DotPikouf は Windows x64 向けのドット絵・ループ編集ソフトです。[English README](README.md)

OpenAI GPT-6.2 Sol を使って開発しました。[設計思想（英語）](docs/DESIGN.md)

初期表示は英語です。**Settings → General → Language** で **日本語** を選び、**Save** を押すと表示が切り替わります。

- **ショートカット**では検索、割り当て、解除、既定値へのリセットができます。
- **レイアウト**では描画ツールとインスペクターを左右、タイムラインを上下に配置できます。画面の **⠿** をドラッグして移動でき、配置はJSONに保存されます。
- **プラグイン**では ZIP を追加し、信頼確認でハッシュを確認してから、別途有効化します。オン・オフ、信頼の解除、プラグイン独自の設定を扱えます。対応 API は **1.0** です。
- 実行ファイル型は承認後に別プロセスで起動されます。実行時間とメモリに上限があります。Windowsユーザーのファイル・ネットワーク権限は維持されるため、発行元と配布物を確認してください。

新規作品は一辺16〜512px、1〜20 FPS、1〜240コマを選べます。旧版の `.totomori` を開き、新しい `.dotpikouf` に保存できます。アプリ設定は `%LOCALAPPDATA%\DotPikouf\settings.json`、プラグイン管理は同じ場所の `plugins.json` に保存します。

[公開MCP操作仕様](docs/MCP.md)からSTDIOクライアントを構成できます。画像の閲覧は `image_view`、編集は `scene_apply` を使用します。MCP編集は画面のUndoで取り消せます。

[プラグイン仕様（英語）](docs/PLUGINS.md) · [開発ガイド（英語）](docs/DEVELOPMENT.md)
