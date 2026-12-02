# DotPikouf design philosophy

DotPikouf starts with a simple idea: one pixel-art scene can feel alive indefinitely. A still image and a looping animation are two outputs from the same editable project. Version 1.0 is an early public version. Its scope is a small Windows editor whose file formats and automation behavior a contributor can understand and test.

## Preserve the pixel grid

The project stores palette indexes and keeps its native resolution independent of the zoom level. Preview and export reuse the same renderer. Integer export scaling keeps edges sharp, and the shared palette provides a consistent color vocabulary for hand drawing, image conversion, and automated edits.

## Keep creative edits reversible

The editor and MCP apply changes through the same command history. One accepted MCP batch creates one undo entry, which the artist can reverse in the GUI. Revision checks surface concurrent edits before they are committed. MCP clients can inspect the current canvas and layers so that edits can be based on the actual image and state.

## Keep projects portable across versions

Project JSON, application preferences, the plug-in API, and the MCP contract have independent versions. The editor retains a reader for legacy scenes, and projects store the pixels produced by plug-in effects. Layout preferences and trust decisions belong to the local profile. A project can open without the plug-ins that were used to create it.

## Give extensions explicit boundaries

Prefer declarative extensions when a recipe or layout can express the behavior. Native workers require approval of a specific package fingerprint and a separate enable action. Workers run outside the editor process under Windows job limits. This is failure containment. Approved native code still has the Windows user's file and network permissions.

## Make the project legible to contributors

English is the default interface and documentation language. Japanese is a built-in option. The [MCP contract](MCP.md), [plug-in API](PLUGINS.md), and [development guide](DEVELOPMENT.md) document the behavior that other clients and contributors can build on.

Built with OpenAI GPT-6.2 Sol.
