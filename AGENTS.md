# AGENTS.md

DotPikouf is a Windows x64 pixel-art editor. English is the default for the editor, repository documentation, sample content and public API descriptions. Maintain Japanese localization for editor-owned text and preserve user-authored names.

## Compatibility boundaries

- Scene JSON is `dotpikouf.scene` v2. Keep the migration from `totomori.scene` v1 in `model.py`. Changing settings or installing a plug-in must never be required to open an existing scene.
- `settings.json` version 1 is additive. Preserve values from old settings files and default missing fields. Keep installed package state and MCP credentials in their separate files.
- Normalize GUI edits and MCP edits through `History.apply` in `commands.py`. One batch creates at most one undo entry. Replace pixel buffers instead of mutating shared snapshots.
- The renderer is not coupled to plug-ins. Effect workers operate on snapshots and commit a validated indexed cel only through the common history. The editor, project codecs, and file formats must function after a plug-in is disabled or removed.
- Plug-in API 1.0 is a published external contract. Keep its package validation, trust state, worker lifecycle, and adapters in `plugins.py`, `plugin_process.py`, and `plugin_actions.py`. The host never imports external plug-in modules. Keep incompatible future APIs side by side with published versions.
- Review trust by immutable package fingerprint. Installation, trust and enablement are separate, and a package update starts disabled. Refuse to resume a native worker until Windows job assignment and limits are established.
- MCP tool names, published operation IDs and capability fields are stable. Update the runtime schema and regenerate [the machine-readable specification](docs/schemas/mcp-tools-1.0.json) together. Keep older `scene_preview` and initialization support.

## Verification

Run `python -m unittest discover -s tests -v`, then `.\build.ps1` for Windows changes. In the shipped EXE, verify the English default, Japanese setting, docking and shortcut persistence, and the plug-in trust dialog. Exercise an opt-in worker failure and confirm the editor stays responsive. MCP must still return PNG content and GUI Undo must restore a remote edit.

Do not commit personal profiles, trust state, tokens, test exports, build output or executables.
