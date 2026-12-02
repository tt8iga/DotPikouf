# DotPikouf 1.0 の使い方

現在、EXEの公開リリースはありません。ソース版を利用してください。EXEの説明はローカルビルド向けです。[リリースノートと公開手順](docs/RELEASE.md)

DotPikouf は Windows x64 向けのドット絵・ループ編集ソフトです。[English README](README.md)

OpenAI GPT-6.2 Sol を使って開発しました。[設計思想（英語）](docs/DESIGN.md)

### WindowsソースZIP

1. [公式の64ビット版Python 3.14](https://www.python.org/downloads/windows/) をTcl/Tkとpip付きでインストールします。Pythonランチャーを有効にするか、PythonをPATHへ追加します。
2. ZIPを書き込み可能なフォルダーに展開し、`Setup.bat` を実行します。インターネット経由でPillowを取得し、フォルダー内の `.venv` にインストールします。
3. `Start-DotPikouf.bat` で起動します。アプリ内のMCP設定には仮想環境のPythonへのパスが入ります。

### Windows EXE ZIP

Windows x64向けの配布ZIPを展開して起動してください。Visual C++ランタイムが未導入の場合は、Microsoftからx64版を入手してください。[Microsoft公式ダウンロード](https://learn.microsoft.com/ja-jp/cpp/windows/latest-supported-vc-redist)

初回起動時に、同梱のWindows版CPythonに組み込まれたMicrosoftコードの条件が表示されます。MCPやCLIを使う前に、同じWindowsアカウントとプロファイルでGUIを起動して条件を確認し、同意してください。[バイナリの再配布手順（英語）](docs/THIRD-PARTY.md#microsoft-code-in-the-windows-binaries)

初期表示は英語です。**Settings → General → Language** で **日本語** を選び、**Save** を押すと表示が切り替わります。

- **ショートカット**では検索、割り当て、解除、既定値へのリセットができます。
- **レイアウト**では描画ツールとインスペクターを左右、タイムラインを上下に配置できます。画面の **⠿** をドラッグして移動でき、配置はJSONに保存されます。
- **プラグイン**では ZIP を追加し、信頼確認でハッシュを確認してから、別途有効化します。オン・オフ、信頼の解除、プラグイン独自の設定を扱えます。対応 API は **1.0** です。
- 実行ファイル型は承認後に別プロセスで起動されます。実行時間とメモリに上限があります。Windowsユーザーのファイル・ネットワーク権限は維持されるため、発行元と配布物を確認してください。

新規作品は一辺16〜512px、1〜20 FPS、1〜240コマを選べます。旧版の `.totomori` を開き、新しい `.dotpikouf` に保存できます。アプリ設定は `%LOCALAPPDATA%\DotPikouf\settings.json`、プラグイン管理は同じ場所の `plugins.json` に保存します。

### MCP接続

1. DotPikoufを開いたままにします。STDIO対応のMCPクライアントは、同じWindowsユーザー・セッションで起動してください。
2. DotPikoufの **MCP** を開き、利用するクライアントに合わせて **JSON** または **Codex TOML** をコピーします。クライアントのMCP設定に `dotpikouf` サーバーを追加して再読み込みしてください。
3. `scene_context` で現在の作品名や解像度を確認し、`image_view` で画像を取得できます。編集は `scene_apply` を使用します。MCP編集は画面のUndoで取り消せます。 [公開MCP操作仕様](docs/MCP.md)

PNG・GIF・APNGはそのまま書き出せます。WebM・MP4には別途FFmpegが必要です。`DOTPIKOUF_FFMPEG` に `ffmpeg.exe` の絶対パスを設定するか、FFmpegのフォルダーを `PATH` に追加してアプリを再起動します。 [FFmpegの入手先](https://ffmpeg.org/download.html)

[プラグイン仕様（英語）](docs/PLUGINS.md) · [開発ガイド（英語）](docs/DEVELOPMENT.md)
