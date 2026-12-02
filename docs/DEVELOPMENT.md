# Development and Compatibility

## Code map

| Area | Files |
| --- | --- |
| Entry points | `main.py`, `dotpikouf/entry.py` |
| Scene JSON, edits and history | `model.py`, `commands.py` |
| Renderer and built-in codecs | `render.py`, `export.py` |
| Canvas, tools, timeline and dialogs | `ui.py`, `stage.py`, `panels.py`, `timeline.py`, `dialogs.py` |
| Workspace and JSON preferences | `settings.py`, `preferences_ui.py`, `shortcut_defs.py` |
| Localization | `i18n.py`, `locale_text.py` |
| External packages and worker jobs | `plugins.py`, `plugin_ui.py`, `plugin_actions.py`, `plugin_process.py` |
| MCP transport and schemas | `mcp.py`, `docs/schemas/mcp-tools-1.0.json` |

## Backward compatibility

- `.totomori` uses `totomori.scene` v1 and remains readable through `migrate()`. The current `.dotpikouf` project format is `dotpikouf.scene` v2.
- Pixel buffers are top-left row-major palette indexes. Project JSON stores pixels as `[[index,count],...]` RLE or `{"encoding":"base64","data":"…"}`. Transparency is index 0.
- Layout, shortcuts and language default to safe settings when absent. User projects contain neither plug-in settings nor third-party code. A committed plug-in effect is ordinary indexed cel data.
- Plug-in API, project file format, desktop preferences and MCP contract are versioned independently. Change the appropriate contract, test older input, and avoid shifting existing defaults or clearing trust implicitly outside installation/update flows.

## CLI and tests

```powershell
python main.py
python main.py --mcp-spec
python main.py --export input.dotpikouf out.mp4 --scale 2
python scripts/refresh_mcp_spec.py
python -m unittest discover -s tests -v
.\build.ps1
```

The MCP tool contract is generated from runtime declarations. The CLI exports PNG, GIF, and APNG from saved projects and uses a separately installed FFmpeg for WebM and MP4. GUI export also lists enabled codec plug-ins.

The repository’s workflow uses the official Windows x64 Python 3.14.10 build. It starts the executable from the generated ZIP with a clean profile and system-only `PATH`, connects through MCP, and verifies a PNG response. Video tests use an external FFmpeg.

Distribute only the ZIP produced by this build. The packaging step verifies the embedded Expat binary and rejects copies of the Microsoft runtime, FFmpeg and optional OpenSSL modules. Use a fresh output folder and verify the ZIP before attaching it to a release. Keep older binaries and build directories out of distribution folders and Git. The project source uses the [MIT license](../LICENSE). The [third-party notices](THIRD-PARTY.md) cover bundled components separately.


## Dependencies

Runtime dependencies are declared only in `pyproject.toml`; `requirements.txt` installs the local project. Pillow 13.0.0 is the sole third-party runtime Python dependency. Tkinter and ctypes come from Python; FFmpeg is an optional external executable. PyInstaller and its hooks are build-only dependencies.
