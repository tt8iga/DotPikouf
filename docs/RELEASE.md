# First release draft — DotPikouf 1.0

Status: unpublished. This is release text and a maintainer checklist, not an available binary download. No tag or GitHub Release was created by this change.

## Release notes

DotPikouf is a Windows x64 pixel-art and loop editor with layered drawing, tilemaps, transform keys and a timeline. It includes English and Japanese interfaces, persistent docking and shortcuts, image conversion, and PNG/GIF/APNG export. WebM and MP4 export require a separately installed FFmpeg.

Local MCP clients can inspect the canvas and edit through the same undo history as the GUI. Plug-in API 1.0 supports optional effects, codecs and layouts with explicit trust and enablement.

This distribution aligns the runtime dependency on Pillow 13.0.0. Existing `.dotpikouf` and legacy `.totomori` projects remain supported.

## Intended assets

- `DotPikouf-1.0-windows-x64.zip`: built and validated on Windows x64.
- `DotPikouf-1.0-windows-source.zip`: source archive with the `DotPikouf/` prefix.

The EXE package requires the Microsoft Visual C++ v14 x64 runtime and acceptance of the included Microsoft redistribution terms. Keep all bundled notices with the executable. Python is required for the source package only. FFmpeg is obtained separately.

## Publication checklist

1. Review and commit the intended source changes separately. Do not publish an older commit as containing uncommitted fixes.
2. On Windows x64 with the documented Python version, install `requirements-build.txt`, run `python -m unittest discover -s tests -v`, then `.\build.ps1`.
3. Extract the generated ZIP into a clean directory and run `python scripts/smoke_windows_exe.py <path-to-DotPikouf.exe>`. Follow the FFmpeg setup in CI for video checks.
4. Verify English default, Japanese switching, docking and shortcut persistence, plug-in trust and opt-in worker failure, MCP PNG content, and GUI Undo of a remote edit. Check the notices and archive contents.
5. Create the source archive using the command in README, from the verified commit. Prepare SHA-256 checksums of both ZIPs.
6. Create tag `v1.0` at that verified commit and a GitHub release draft using the release notes above. Attach both verified ZIPs and checksums; publish only after the Windows checks pass. If that version has already been published, choose a new version and update package metadata and filenames together.

## Verification for this working copy

Linux / Python 3.12 / Pillow 13.0.0: core, feature and plug-in tests can run. Native Windows clipboard imports block the unmodified GUI shortcut suite on Linux. Windows EXE build and packaged GUI verification remain required before publication.
