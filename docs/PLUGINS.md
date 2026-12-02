# DotPikouf Plug-in API 1.0

[Manifest JSON Schema](schemas/plugin-manifest-1.0.schema.json) · [Example plug-ins](../examples/plugins)

A plug-in is a ZIP with `plugin.json` at its root and, for the `native` runtime only, a self-contained Windows `worker.exe`. One package contributes one effect, codec, or layout. Use a stable reverse-domain ID and set `"api_version": "1.0"`. The app build, project format and plug-in API are separate versions.

## Install and trust

Open **Settings → Plug-ins → Install ZIP**. The host validates and stages the package, then opens a trust review showing the publisher, ID, version and package SHA-256. A new or updated package is off. **Trust This Build** approves its exact fingerprint, and **Enable** separately permits use. **Disable** stops future calls, and **Revoke Trust** clears approval. The publisher label is supplied by the package author.

The fingerprint hashes the domain separator `DotPikouf plug-in 1.0\u0000`, eight big-endian bytes encoding the manifest byte count, the original manifest bytes, and the native executable bytes when present. Changing byte content requires a fresh installation and approval. The host verifies executable bytes again before launch.

### Runtimes

| Kind | Runtime | Contribution |
| --- | --- | --- |
| `effect` | `recipe` | A data-only sequence of `flip_x`, `flip_y`, `grayscale`, `tint` or `offset`. |
| `effect` | `native` | An executable returning a same-size PNG for the selected raw cel. |
| `codec` | `builtin` | An export preset that maps an extension to a built-in format. |
| `codec` | `native` | An executable encoding a frame sequence into an output byte stream. |
| `layout` | `layout` | A preset for tool, inspector and timeline docking. |

Effects run on a snapshot of the current pixel cel and are mapped back to the shared palette. A successful change adds one undo entry. If the scene changed while the effect was running, the result is discarded. Projects contain committed pixels and can be shared independently of the effect. Codec plug-ins appear in GUI export when enabled. Layout presets are loaded into the Layout tab and saved with the editor preferences.

A manifest can define up to 16 settings of type `boolean`, `integer` or `choice`. Each has an `id`, `label` and `default`. Integers have `min` and `max`, and choices have `choices`. Recipe integer parameters can refer to an integer setting using `"$setting_id"`; the setting's entire range must fit the parameter. RGB tint values use `#RRGGBB`.

## Native worker protocol

The executable must be a standalone Windows program. The host runs a fresh copy for each call with this argument list:

```text
worker.exe --dotpikouf-plugin <absolute-path-to-request.json>
```

The request directory is the working directory. Request and response files are UTF-8 JSON. Input and output names are relative to this private job directory. Use the paths and fields in the request. The worker must write `response.json` with `{"api_version":"1.0","status":"ok"}` and exit with code 0 on success. A managed error can use `status: "error"` and a short `message`.

| Action | Request fields alongside `api_version` and `settings` | Output |
| --- | --- | --- |
| `effect` | `action`, `input: "input.png"`, `output: "result.png"`, `width`, `height`, `palette` | Same-size PNG, up to 8 MiB. |
| `codec` | `action`, `input: "frames"`, `pattern: "%04d.png"`, `output: "result.bin"`, `extension`, `width`, `height`, `fps`, `frames`, `frame`, `loop` | Non-empty file, up to 256 MiB. The host owns the destination path. |

Codec frames are numbered from `0000.png`. Maximum total native codec input is 192 × 1024² pixels across all frames. The worker has a 6-second effect or 60-second codec deadline. The Windows job limits the process tree to eight processes and 768 MiB of committed memory. The executable is created suspended and is resumed only after job assignment. Failures return to the editor, leave the current scene or existing export intact, and turn the plug-in off.

Native workers run with the user's OS permissions after explicit approval. The job is for failure containment, timeouts and memory limits. It does not sandbox filesystem or network access. Declarative packages do not launch third-party code. [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
