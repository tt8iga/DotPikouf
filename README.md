# DotPikouf 1.0

![Cyberpunk Naha pixel-art animation](assets/cyberpunk-naha.gif)

A Windows x64 pixel-art and loop editor with a layered canvas, tilemaps, a keyframe timeline, and local MCP automation.

Built with OpenAI GPT-6.2 Sol. See the [design philosophy](docs/DESIGN.md) and [MIT license](LICENSE).

## Start here

### Windows source ZIP

This ZIP contains the editor source and assets. Python, native dependency binaries and FFmpeg are installed separately.

1. Install 64-bit [Python 3.14 for Windows](https://www.python.org/downloads/windows/) with Tcl/Tk and pip. Keep the Python launcher enabled, or add Python to PATH.
2. Extract the ZIP to a writable folder and run `Setup.bat`. It creates a local `.venv` and downloads the pinned Pillow dependency from PyPI using pip. Setup needs internet access.
3. Run `Start-DotPikouf.bat`. After updating the source, run `Setup.bat` again to apply dependency changes.

### Windows EXE ZIP

No EXE release is published yet. These instructions apply to locally built packages. Run from source for now; see the [release notes and checklist](docs/RELEASE.md).

Extract the Windows x64 ZIP before starting the editor. Install the [Microsoft Visual C++ v14 x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) directly from Microsoft if it is missing. Keep the license notices from the ZIP with the executable.

On first launch, review and accept the terms for Microsoft code linked into the bundled Windows CPython binaries. Open the GUI once from the same Windows account and profile before starting MCP or using the export CLI. [Binary redistribution instructions](docs/THIRD-PARTY.md#microsoft-code-in-the-windows-binaries)

1. Start `DotPikouf.exe`. The default interface is English. To use Japanese, open **Settings → General → Language**, select **日本語**, and save. [日本語の使い方](README.ja.md)
2. Open the included **Lantern by the Lake** project or create a project from 16–512 pixels per side. Set the frame rate to 1–20 FPS and the loop length to 1–240 frames. Press Space to play by default.
3. Draw with a project-wide palette. Scale individual layers from 25% to 400% independently on each axis. Transform keys interpolate position, opacity and scale across the loop boundary.
4. Use **Pixelate Image** to preview mosaic size, edge detail, dithering and cropping before making a cel. **Layer Effects** includes motion blur, grayscale, sepia and tint.
5. Save the editable `.dotpikouf` project. Legacy `.totomori` projects open in the editor and save to a new `.dotpikouf` file.

Copy the current layer or its selection with Ctrl+C, or the composite with Ctrl+Shift+C. The default bindings include Ctrl+V to paste and Ctrl+J to duplicate a layer. The **Shortcuts** tab lists all configurable commands.

## Settings and workspace

- **General** has language, light/dark theme, startup project, grid, new-project defaults and export scale.
- **Shortcuts** is searchable. Assign keys per action, clear a binding or restore defaults.
- **Layout** controls the drawing tools, inspector and timeline. Drag a panel's **⠿** handle to dock it. Sidebars go left or right, and the timeline goes above or below the canvas.
- **Plug-ins** installs, reviews, enables and configures external effect, codec and layout packages. A newly installed package always opens a trust review and remains off until enabled.

Preferences are stored as UTF-8 JSON in `%LOCALAPPDATA%\DotPikouf\settings.json`. Installed plug-in approvals and settings are stored in `plugins.json`. A separate `mcp.key` protects local MCP communication. To use a different profile directory, set `DOTPIKOUF_DATA_DIR` for both the editor and its MCP process. See [the example settings](config/settings.example.json).

## Export

Export the current frame as PNG or export a loop as GIF or APNG directly. GIF and APNG store an infinite-loop flag. WebM and MP4 store one cycle, which can repeat in the player. Export scale is an integer from 1 to 8. Video transparency is filled with the first palette color. H.264 output pads odd video dimensions on the right or bottom.

**WebM / MP4 setup.** Obtain FFmpeg separately from a trusted provider. Use a build with `libvpx-vp9` for WebM or `libx264` for MP4. Set `DOTPIKOUF_FFMPEG` to the absolute path of `ffmpeg.exe`, or add its directory to `PATH`. Restart DotPikouf after changing either setting. [FFmpeg download options](https://ffmpeg.org/download.html)

## MCP clients and plug-in developers

1. Open DotPikouf on the Windows PC that will run your STDIO-capable MCP client. Keep the editor open under the same Windows user and session.
2. In the editor, choose **MCP** and copy **JSON** or **Codex TOML**, depending on your client. The source ZIP generates a command for the local `.venv` interpreter with `main.py --mcp`. The EXE ZIP generates a command for the application executable with `--mcp`. Add the `dotpikouf` server entry to your client's MCP settings and reload the client.
3. Ask the client to call `scene_context`. A successful response includes the project name, canvas dimensions, and revision. Call `image_view` to preview the canvas. If you set `DOTPIKOUF_DATA_DIR`, give the editor and client-launched server the same value.

- [Public MCP operation guide](docs/MCP.md) and [machine-readable MCP tool contract 1.0](docs/schemas/mcp-tools-1.0.json) for any compatible STDIO client. `image_view` returns PNG image blocks. A successful `scene_apply` batch produces one shared Undo entry.
- [Plug-in API 1.0](docs/PLUGINS.md), [manifest JSON Schema](docs/schemas/plugin-manifest-1.0.schema.json) and [example packages](examples/plugins).
- [Development and compatibility](docs/DEVELOPMENT.md), [AGENTS.md](AGENTS.md), [change log](CHANGELOG.md) and [third-party notices](docs/THIRD-PARTY.md).

Install native plug-ins only from publishers and builds you trust. The trust dialog shows the package fingerprint and approval is separate from enabling it. Native workers retain the Windows user's file and network permissions. The separate Windows job contains failures and limits execution time and memory. Declarative packages contain data only.

## Run from source

To make the source-only Windows archive from a committed revision, run `git archive --format=zip --prefix=DotPikouf/ --output=DotPikouf-1.0-windows-source.zip HEAD` in the repository. Git archives only committed files, so the local `.venv` and build products stay out of the ZIP.

Use the official 64-bit Python 3.14.10 Windows build. From PowerShell in the repository root:

```powershell
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python main.py
.\build.ps1
```

The build produces `dist\DotPikouf.exe` and the validated `dist\DotPikouf-1.0-windows-x64.zip`. Use the ZIP for distribution. For commands and examples, see the [development guide](docs/DEVELOPMENT.md).
