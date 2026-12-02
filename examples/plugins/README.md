# Plug-in examples

Each folder contains a manifest for [API 1.0](../../docs/PLUGINS.md).

- `warm-mirror` is a declarative effect recipe with an adjustable tint.
- `right-dock` puts both sidebars on the right and the timeline on top.
- `png-preset` registers a built-in PNG export preset.
- `native-reverse` is a minimal C# worker.

For a declarative example, ZIP only its `plugin.json` at the ZIP root. In the editor use **Settings → Plug-ins**, review the fingerprint, trust the build and enable it. A codec preset appears in Export; effect and layout packages have an action in the Plug-ins tab.

For the native example, compile `Worker.cs` and ZIP just `plugin.json` and `worker.exe` at the root. From PowerShell in that example directory:

```powershell
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $csc /nologo /target:exe /out:worker.exe /reference:System.Drawing.dll /reference:System.Web.Extensions.dll Worker.cs
```
