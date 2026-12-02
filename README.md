# DotPikouf 1.0

![Cyberpunk Naha pixel-art animation](assets/cyberpunk-naha.gif)

A Windows x64 pixel-art and loop editor with a layered canvas, tilemaps, a keyframe timeline, and local MCP automation.

Built with OpenAI GPT-6.2 Sol. See the [design philosophy](docs/DESIGN.md) and [MIT license](LICENSE).

## Start here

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

Export the current frame as PNG or export a loop as GIF, APNG, WebM or MP4. GIF and APNG store an infinite-loop flag. WebM and MP4 store one cycle, which can repeat in the player. Export scale is an integer from 1 to 8. Video transparency is filled with the first palette color. H.264 output pads odd video dimensions on the right or bottom.

## MCP clients and plug-in developers

- [Public MCP operation guide](docs/MCP.md) and [machine-readable MCP tool contract 1.0](docs/schemas/mcp-tools-1.0.json) for any compatible STDIO client. `image_view` returns PNG image blocks. A successful `scene_apply` batch produces one shared Undo entry.
- [Plug-in API 1.0](docs/PLUGINS.md), [manifest JSON Schema](docs/schemas/plugin-manifest-1.0.schema.json) and [example packages](examples/plugins).
- [Development and compatibility](docs/DEVELOPMENT.md), [AGENTS.md](AGENTS.md), [change log](CHANGELOG.md) and [third-party notices](docs/THIRD-PARTY.md).

Native plug-ins are opt-in. The trust dialog identifies the exact package fingerprint and explains that the worker retains Windows user permissions. Native worker failures and timeouts are contained by a separate Windows job. Declarative packages contain data only.

## Run from source

Use 64-bit Python 3.10 on Windows. From PowerShell in the repository root:

```powershell
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python main.py
.\build.ps1
```

The build produces `dist\DotPikouf.exe`. For commands and examples, see the [development guide](docs/DEVELOPMENT.md).
