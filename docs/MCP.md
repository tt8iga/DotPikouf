# DotPikouf Public MCP API

**Operation contract 1.0** · **JSON-RPC over STDIO** · [Machine-readable contract](schemas/mcp-tools-1.0.json)

DotPikouf accepts any MCP client that supports the documented STDIO transport. Keep the editor open under the same Windows user and session. The app's **MCP** dialog generates JSON or Codex TOML for the local executable.

```json
{
  "mcpServers": {
    "dotpikouf": {
      "command": "D:\\Apps\\DotPikouf.exe",
      "args": ["--mcp"]
    }
  }
}
```

Stdout contains only newline-delimited JSON-RPC messages. The server supports [2026-07-28 discovery](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning) and handshake-based initialization for 2025-11-25, 2025-06-18, 2025-03-26 and 2024-11-05. Call `tools/list` after discovery or initialization. Use `tools/call` with the tool name and `arguments`. The GUI bridge uses a same-profile local named pipe and an authentication key.

## Tools

| Tool | Purpose |
| --- | --- |
| `scene_context` | Read the selected project, revision, palette, playhead, layer IDs, transforms, effects, tile IDs and Undo/Redo summary. |
| `image_view` | Return a PNG image block plus metadata. Targets are `canvas`, `layer`, or `reference`. |
| `scene_preview` | Backward-compatible composited PNG at the specified frame or playhead. |
| `layer_region` | Read at most 4,096 layer-local pixels as `[palette index, run length]` pairs. |
| `tile_context` | Read one tile's indexed pixels and dimensions. |
| `scene_apply` | Atomically apply 1–128 operations with the current revision and optional history label. |
| `scene_undo`, `scene_redo` | Step the shared GUI history with the current revision. |

The PNG is in an MCP `content` item with `type: "image"`, `mimeType: "image/png"`, and Base64 in `data`. Metadata is also returned as `structuredContent`. `image_view` can crop using `region: {x,y,width,height}` and magnify using `scale` from 1 to 4. A reference is an image explicitly chosen in the GUI, with its output long side limited to 768 pixels. Tilemaps can also be read as layer images.

## Mutation operations

| Group | Operation IDs |
| --- | --- |
| Project | `scene.set` |
| Layers | `layer.add`, `layer.set`, `layer.remove`, `layer.move`, `layer.duplicate`, `layer.effect` |
| Pixels | `pixel.paint`, `pixel.paste` |
| Animation | `cel.set`, `key.set` |
| Palette | `palette.set` |
| Tiles | `tile.size`, `tile.set`, `tile.remove`, `tile.paint` |
| Scene effects | `effect.set` |

Coordinates, frames and layer order are zero-based. Layer order starts at the bottom. Painting uses layer-local coordinates, while `image_view` with `rendered: true` uses canvas coordinates. Tiles use map-cell coordinates. Palette index 0 is transparent. `layer.add` accepts an optional caller-chosen unique ID, allowing later operations in the same batch to use the layer.

Send the latest revision with mutations. If another edit changed it, call `scene_context` again and review your planned edit. Operation failures leave the scene unchanged. One successful batch creates one Undo entry, which the user can reverse with the editor’s Undo command. A mutation reports `changed` and `revision`. `scene_apply` also returns `results` in operation order, including newly created IDs where applicable. Tool-level errors use `isError: true` with a human-readable text block. Save the scene in the GUI to persist edits.

### Example

First call `scene_context` to get the actual revision. Replace the sample revision below before sending this request.

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "method": "tools/call",
  "params": {
    "name": "scene_apply",
    "arguments": {
      "revision": 123456789,
      "label": "Add a glint",
      "operations": [
        {"op":"layer.add","id":"example-glint","kind":"pixel","name":"Glint"},
        {"op":"pixel.paint","layer":"example-glint","frame":0,"color":9,"points":[[10,10],[11,10]]}
      ]
    }
  }
}
```

After that call, request `image_view` with `{"target":"canvas","frame":0}`. To reconstruct the raw data or generate type bindings, use the JSON contract above or run `python main.py --mcp-spec`.
