# Change Log

## Unreleased

- Declare Pillow 13.0.0 once in pyproject.toml; install the project from requirements.txt.
- Document the unpublished release status and add a first-release draft and verification checklist.

## Distribution update

- Use a separately installed FFmpeg for WebM and MP4. The Windows executable no longer bundles FFmpeg, PyAV or their codecs.
- Add English and Japanese MCP quick-start steps and launch the packaged Windows app in CI.

## 1.0

- Fixed Space playback when a button has keyboard focus.
- Routed shortcuts before widget defaults, with exact modifier matching and numeric keypad zoom.
- Use 1.0 as the public application version.
- Document the project's design philosophy and development attribution.

## Previous development builds

### 3.0.0

- English defaults in the editor and documentation, with a live Japanese preference.
- One settings window with General, Shortcuts, Layout and Plug-ins.
- Searchable, editable shortcuts and drag-to-dock panels saved in JSON.
- Versioned plug-in API 1.0 for effects, codecs and layouts.
- Opt-in trust, per-package fingerprints, settings, fault isolation and enable/disable controls.
- Public MCP contract 1.0 with machine-readable tool and operation schemas.
- Continued support for the previous scene formats and MCP tool names.

### 2.0.0

- Renamed the project to DotPikouf and added v2 project JSON.
- Added copy, paste, layer duplication, per-axis scaling, pixelation and non-destructive layer effects.
- Added light mode, JSON preferences and MCP's native PNG image tool.

### Initial 1.0.0 build

- Pixel editing, tiled layers, a loop sequencer, five export formats and shared GUI/MCP Undo.
