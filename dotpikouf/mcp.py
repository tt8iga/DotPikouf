"""MCP stdio and authenticated local Windows IPC. The editor owns the document."""

from .i18n import english, tr

import base64
import hashlib
import io
import json
import os
import queue
import secrets
import sys
import threading
import time
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Listener

from PIL import Image

from . import VERSION
from .commands import COMMANDS
from .model import COLOR_MODES, VERSION as SCENE_VERSION, number, runs
from .render import layer_image, layer_pixels, make_tiles, render
from .settings import data_home

LIMIT = 4 * 1024 * 1024
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MODERN = "2026-07-28"
INFO = {"name": "dotpikouf", "version": VERSION}
META_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_CAPS = "io.modelcontextprotocol/clientCapabilities"
META_SERVER = {"io.modelcontextprotocol/serverInfo": INFO}
INSTRUCTIONS = (
    english('DotPikoufの現在開いている作品を編集します。scene_contextでrevision、レイヤーID、色番号を取得してください。scene_applyの全操作は一括で検証・適用され、一回のUndoで戻せます。競合したらコンテキストを再取得してください。座標・フレームは0始まり。色は1始まりで0は透明。layer/atの順序は下から上。image_viewで合成や個別レイヤーをPNGとして閲覧できます。')
)

def obj(properties, required=()):
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}

I = {"type": "integer"}
B = {"type": "boolean"}
S = {"type": "string"}
COLOR = {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"}
FRAME = {"type": "integer", "minimum": 0, "maximum": 239}
LAYER = {"type": "string", "description": english('scene_context で取得するレイヤーID')}
TILE = {"type": "string", "description": english('scene_context で取得するタイルID')}
XY = {"type": "array", "items": {"type": "integer", "minimum": 0}, "minItems": 2, "maxItems": 2}
POINTS = {"type": "array", "items": XY, "minItems": 1, "description": english('[x,y] の配列。描画はレイヤーのローカル座標')}
SCALE = {"type": "integer", "minimum": 25, "maximum": 400}
TX = {"x": I, "y": I, "opacity": {"type": "integer", "minimum": 0, "maximum": 100},
      "scale_x": SCALE, "scale_y": SCALE}
REGION = {"x": I, "y": I, "width": I, "height": I}

def enum(*items):
    return {"type": "string", "enum": list(items)}

def op(name, properties, required):
    return obj({"op": enum(name), **properties}, ("op", *required))

OPERATIONS = [
    op("scene.set", {"values": obj({"name": S, "width": I, "height": I, "fps": {"type": "integer", "minimum": 1, "maximum": 20},
                                    "frames": {"type": "integer", "minimum": 1, "maximum": 240},
                                    "camera_x": I, "camera_y": I, "background": I})}, ("values",)),
    op("layer.add", {"name": S, "kind": enum("pixel", "tile"), "at": I,
                     "id": {"type": "string", "description": english('同じバッチの後続操作で参照する、新しい一意のID。省略時は自動生成')}}, ("name",)),
    op("layer.set", {"layer": LAYER, "values": obj({"name": S, "visible": B, "locked": B, "parallax": I, "wrap": B, **TX})}, ("layer", "values")),
    op("layer.remove", {"layer": LAYER}, ("layer",)),
    op("layer.move", {"layer": LAYER, "at": I}, ("layer", "at")),
    op("layer.duplicate", {"layer": LAYER, "name": S}, ("layer",)),
    op("pixel.paint", {"layer": LAYER, "frame": FRAME, "points": POINTS, "color": I, "mode": enum("pixels", "line", "fill")},
       ("layer", "frame", "points", "color")),
    op("pixel.paste", {"layer": LAYER, "frame": FRAME, **REGION, "keep_under_transparency": B,
                        "pixels": {"description": english('左上から行優先の色番号RLE [色番号,連続数]'),
                                   "type": "array", "items": XY}},
       ("layer", "frame", *REGION, "pixels")),
    op("cel.set", {"layer": LAYER, "frame": FRAME, "mode": enum("hold", "blank", "remove")}, ("layer", "frame")),
    op("key.set", {"layer": LAYER, "frame": FRAME, "values": {"anyOf": [obj(TX), {"type": "null"}]}}, ("layer", "frame", "values")),
    op("palette.set", {"index": I, "color": COLOR}, ("index", "color")),
    op("tile.size", {"size": {"type": "integer", "minimum": 4, "maximum": 32}}, ("size",)),
    op("tile.set", {"tile": TILE, "name": S, "pixels": {"type": "array", "items": I, "description": english('tile_size² の色番号を左上から行順に指定')}},
       ("name", "pixels")),
    op("tile.remove", {"tile": TILE}, ("tile",)),
    op("tile.paint", {"layer": LAYER, "points": POINTS, "tile": {"anyOf": [TILE, {"type": "null"}]}}, ("layer", "points")),
]
for effect, fields in (
    ("motion", {"enabled": B, "samples": I, "x": I, "y": I, "strength": I, "follow_keys": B}),
    ("color", {"mode": enum(*COLOR_MODES), "strength": I, "color": I}),
):
    OPERATIONS.append(op("layer.effect", {"layer": LAYER, "effect": enum(effect), "values": obj(fields)}, ("layer", "effect", "values")))
for name, attrs in (
    ("particles", {"count": I, "speed": I, "color": I, "seed": I}),
    ("light", {"x": I, "y": I, "radius": I, "strength": I}),
    ("water", {"line": I, "amplitude": I, "opacity": I, "color": I}),
):
    OPERATIONS.append(op("effect.set", {"effect": enum(name), "values": obj({"enabled": B, **attrs})}, ("effect", "values")))
assert {entry["properties"]["op"]["enum"][0] for entry in OPERATIONS} == set(COMMANDS)

def tool(name, text, schema, read_only=False):
    return {"name": name, "description": text, "inputSchema": schema,
            "annotations": {"readOnlyHint": read_only, "openWorldHint": False}}

EXPECTED = {"type": "integer", "minimum": 0, "description": english('直前に取得した revision')}
TOOLS = [
    tool("scene_context", english('現在の作品、色番号、レイヤー、キー、効果、選択フレーム、共通Undo履歴を取得。最初に呼び出します。'), obj({}), True),
    tool("scene_preview", english('合成済みの、指定フレームのPNGを取得します。省略時は選択フレームです。'), obj({"frame": FRAME}), True),
    tool("image_view", english('画像をMCPのPNG画像ブロックで返します。対象は canvas、layer、reference。layerは省略時に選択中。rendered=falseならレイヤー内の元の絵を返します。referenceは画面で選択した参照画像です。'),
         obj({"target": enum("canvas", "layer", "reference"), "layer": LAYER, "frame": FRAME, "rendered": B,
              "region": obj(REGION, REGION), "scale": {"type": "integer", "minimum": 1, "maximum": 4}}), True),
    tool("layer_region", english('レイヤーの局所ピクセルを行順のRLE [色番号,連続数] で取得します。最大4096画素です。'),
         obj({"layer": LAYER, "frame": FRAME, "x": I, "y": I, "width": I, "height": I}, ("layer", "frame", "x", "y", "width", "height")), True),
    tool("tile_context", english('タイルの色番号を行順のRLE [色番号,連続数] で取得します。'), obj({"tile": TILE}, ("tile",)), True),
    tool("scene_apply", english('編集を原子的に適用します。一回のUndoにまとまります。レイヤーやタイルを作った場合は結果にIDが返ります。'),
         obj({"revision": EXPECTED, "label": S, "operations": {"type": "array", "items": {"oneOf": OPERATIONS}, "minItems": 1, "maxItems": 128}},
             ("revision", "operations"))),
    tool("scene_undo", english('GUIと共通の履歴を一件、取り消します。'), obj({"revision": EXPECTED}, ("revision",))),
    tool("scene_redo", english('GUIと共通の履歴を一件、やり直します。'), obj({"revision": EXPECTED}, ("revision",))),
]
NAMES = {t["name"] for t in TOOLS}
MCP_CONTRACT_VERSION = "1.0"

def public_contract():
    return {"contract_version":MCP_CONTRACT_VERSION,"server":"dotpikouf","transport":"stdio",
            "discovery_versions":[MODERN],"initialize_versions":list(LEGACY),
            "instructions":INSTRUCTIONS,"tools":TOOLS}

def scene_context(history, frame, selection, reference=None):
    scene = history.scene
    return {
        "schema_version": 2, "project_version": SCENE_VERSION, "name": scene.name, "width": scene.width, "height": scene.height,
        "fps": scene.fps, "frames": scene.frames, "duration_seconds": round(scene.frames / scene.fps, 6),
        "playhead": frame, "selected_layer": selection, "palette": {str(i): c for i, c in enumerate(scene.palette, 1)},
        "transparent": 0, "background": scene.background, "tile_size": scene.tile_size, "tile_grid": list(scene.grid),
        "reference": {"name": reference[0], "width": reference[1].width, "height": reference[1].height} if reference else None,
        "camera": {"x": scene.camera_x, "y": scene.camera_y}, "effects": scene.effects,
        "tiles": [{"id": t.id, "name": t.name} for t in scene.tiles],
        "layers": [{"id": l.id, "name": l.name, "kind": l.kind, "visible": l.visible, "locked": l.locked,
                    "x": l.x, "y": l.y, "opacity": l.opacity, "parallax": l.parallax, "wrap": l.wrap,
                    "scale_x": l.scale_x, "scale_y": l.scale_y, "effects": l.effects,
                    "cels": sorted(l.cels), "tile_count": len(l.tiles),
                    "keys": [{"frame": f, **v} for f, v in sorted(l.keys.items())]} for l in scene.layers],
        **history.context(),
    }

def image_result(history, frame, selection, args, reference=None, legacy=False):
    scene = history.scene
    target = args.get("target", "canvas")
    metadata = {"target": target, "revision": history.revision}
    if target == "reference":
        if not reference:
            raise ValueError(tr('ファイルメニューでMCPに見せる参照画像を選択してください'))
        metadata["name"], image = reference
    elif target in ("canvas", "layer"):
        index = number(args.get("frame", frame), 0, scene.frames - 1, "frame")
        metadata["frame"] = index
        if target == "canvas":
            image = render(scene, index)
        else:
            layer = scene.layer(args.get("layer", selection))
            rendered = args.get("rendered", False)
            if type(rendered) is not bool:
                raise ValueError(tr('rendered は true または false を指定してください'))
            image = layer_image(scene, layer, index, rendered)
            metadata.update(layer=layer.id, name=layer.name, rendered=rendered)
    else:
        raise ValueError(tr('画像の対象は canvas、layer、reference から選んでください'))
    if args.get("region") is not None:
        region = args["region"]
        x = number(region["x"], 0, image.width - 1, "x")
        y = number(region["y"], 0, image.height - 1, "y")
        w = number(region["width"], 1, image.width - x, "width")
        h = number(region["height"], 1, image.height - y, "height")
        image = image.crop((x, y, x + w, y + h))
        metadata["region"] = {"x": x, "y": y, "width": w, "height": h}
    width, height = image.size
    scale = number(args.get("scale", 1 if legacy or target == "reference" else min(3, max(1, 768 // max(image.size)))), 1, 4, "scale")
    image_size = width * scale, height * scale
    if target == "reference" and max(image_size) > 768:
        reduction = 768 / max(image_size)
        image_size = tuple(max(1, round(value * reduction)) for value in image_size)
    elif max(image_size) > 1536:
        raise ValueError(tr('画像の出力は一辺1536pxまでです。倍率を下げるか、範囲を指定してください'))
    if image.size != image_size:
        image = image.resize(image_size, Image.Resampling.LANCZOS if target == "reference" else Image.Resampling.NEAREST)
    data = io.BytesIO()
    image.save(data, format="PNG")
    metadata.update(width=width, height=height, image_width=image.width, image_height=image.height)
    metadata["image_png"] = base64.b64encode(data.getvalue()).decode("ascii")
    return metadata

def execute(history, frame, selection, name, args, reference=None):
    scene = history.scene
    if name == "scene_context":
        return scene_context(history, frame, selection, reference)
    if name in ("scene_preview", "image_view"):
        return image_result(history, frame, selection, args, reference, legacy=name == "scene_preview")
    if name == "tile_context":
        tile = scene.tile(args["tile"])
        return {"id": tile.id, "name": tile.name, "size": scene.tile_size, "runs": runs(tile.pixels), "revision": history.revision}
    if name == "layer_region":
        layer = scene.layer(args["layer"])
        index = number(args["frame"], 0, scene.frames - 1, "frame")
        x = number(args["x"], 0, scene.width - 1, "x")
        y = number(args["y"], 0, scene.height - 1, "y")
        width = number(args["width"], 1, scene.width - x, "width")
        height = number(args["height"], 1, scene.height - y, "height")
        if width * height > 4096:
            raise ValueError(tr('取得できるのは一度に4096画素までです'))
        n = scene.tile_size
        tiles = make_tiles(scene) if layer.kind == "tile" else {}
        image = layer_pixels(scene, layer, index, tiles)
        data = image.crop((x, y, x + width, y + height)).tobytes() if image is not None else bytes(width * height)
        result = {"revision": history.revision, "frame": index, "x": x, "y": y, "width": width, "height": height, "runs": runs(data)}
        if layer.kind == "tile":
            result["placements"] = [[tx, ty, t] for (tx, ty), t in sorted(layer.tiles.items())
                                    if x // n <= tx <= (x + width - 1) // n and y // n <= ty <= (y + height - 1) // n]
        return result
    if name == "scene_apply":
        history.expect(args["revision"])
        return history.apply(args["operations"], args.get("label"), "MCP")
    if name in ("scene_undo", "scene_redo"):
        history.expect(args["revision"])
        return history.step(redo=name == "scene_redo")
    raise ValueError(tr('MCPツールが見つかりません'))

def endpoint():
    home = data_home()
    identity = hashlib.sha256(str(home.resolve()).lower().encode()).hexdigest()[:24]
    return home, rf"\\.\pipe\LOCAL\DotPikouf.Editor.{identity}"

def secret(create=False):
    home, address = endpoint()
    path = home / "mcp.key"
    if create and not path.exists():
        home.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as stream:
                stream.write(secrets.token_bytes(32))
        except FileExistsError:
            pass
    data = path.read_bytes()
    if len(data) != 32:
        raise OSError(tr('MCP認証キーが無効です'))
    return address, data

def encode(obj_):
    return json.dumps(obj_, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

class Broker:
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        make_mutex = kernel.CreateMutexW
        make_mutex.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        make_mutex.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        suffix = endpoint()[1].rsplit(".", 1)[1]
        mutex = make_mutex(None, False, "Local\\DotPikouf.Editor." + suffix)
        duplicate = ctypes.get_last_error() == 183
        if not mutex:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if duplicate:
                raise OSError(tr('別のDotPikoufウィンドウがMCPに接続しています'))
            address, key = secret(create=True)
            self.listener = Listener(address, family="AF_PIPE", authkey=key)
        except OSError:
            kernel.CloseHandle(mutex)
            raise
        self.mutex = mutex
        self.requests = queue.Queue(maxsize=16)
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                connection = self.listener.accept()
            except (AuthenticationError, EOFError, BrokenPipeError, ConnectionResetError):
                continue
            except OSError:
                return
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection):
        try:
            with connection:
                if not connection.poll(5):
                    return
                request = json.loads(connection.recv_bytes(LIMIT))
                reply = queue.Queue(maxsize=1)
                try:
                    self.requests.put_nowait((request, reply, time.monotonic() + 12))
                except queue.Full:
                    connection.send_bytes(encode({"error": tr('エディターが処理中です')}))
                    return
                try:
                    response = reply.get(timeout=13)
                except queue.Empty:
                    response = {"error": tr('編集中の操作を完了してからMCPを再試行してください')}
                connection.send_bytes(encode(response))
        except (OSError, EOFError, ValueError, RecursionError):
            pass

    def drain(self, history, get_selection, on_change):
        try:
            request, reply, deadline = self.requests.get_nowait()
        except queue.Empty:
            return
        if time.monotonic() > deadline:
            return
        try:
            frame, selection, reference = get_selection()
            result = execute(history, frame, selection, request["name"], request["args"], reference)
        except (ValueError, KeyError, TypeError, IndexError, RecursionError) as error:
            reply.put({"error": str(error)})
            return
        reply.put({"result": result})
        if result.get("changed"):
            on_change(result)

def call_editor(name, args):
    try:
        address, key = secret()
        with Client(address, family="AF_PIPE", authkey=key) as connection:
            connection.send_bytes(encode({"name": name, "args": args}))
            if not connection.poll(20):
                raise ValueError(tr('エディターからの返答を確認できません。再送前にscene_contextを取得してください'))
            answer = json.loads(connection.recv_bytes(LIMIT))
    except (OSError, EOFError, AuthenticationError) as error:
        raise ValueError(tr('DotPikouf.exe を起動してから再試行してください')) from error
    if "error" in answer:
        raise ValueError(answer["error"])
    return answer["result"]

def tool_reply(name, args, call):
    if name not in NAMES or not isinstance(args, dict):
        return {"content": [{"type": "text", "text": tr('ツール名または引数が無効です')}], "isError": True}
    try:
        result = call(name, args)
    except (ValueError, KeyError, TypeError, IndexError) as error:
        return {"content": [{"type": "text", "text": str(error)}], "isError": True}
    content = []
    if "image_png" in result:
        content.append({"type": "image", "mimeType": "image/png", "data": result.pop("image_png")})
    content.append({"type": "text", "text": encode(result).decode("utf-8")})
    return {"content": content, "structuredContent": result}

def dispatch(message, call=call_editor):
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return error_response(None, -32600, "Invalid Request")
    if "id" not in message:
        return None
    msg_id = message["id"]
    if type(msg_id) not in (str, int):
        return error_response(None, -32600, "Invalid request ID")
    method = message["method"]
    params = message.get("params", {})
    if not isinstance(params, dict):
        return error_response(msg_id, -32602, "Invalid params")
    metadata = params.get("_meta", {})
    if not isinstance(metadata, dict):
        return error_response(msg_id, -32602, "Invalid metadata")
    requested = metadata.get(META_VERSION)
    modern = requested is not None or method == "server/discover"
    if modern:
        if not isinstance(requested, str) or not isinstance(metadata.get(META_CLIENT_CAPS), dict):
            return error_response(msg_id, -32602, "Missing required modern MCP metadata")
        if requested != MODERN:
            response = error_response(msg_id, -32022, "Unsupported protocol version")
            response["error"]["data"] = {"supported": [MODERN], "requested": requested}
            return response
    if method == "initialize":
        requested = params.get("protocolVersion", LEGACY[0])
        result = {"protocolVersion": requested if requested in LEGACY else LEGACY[0],
                  "serverInfo": INFO, "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS}
    elif method == "server/discover":
        result = {"resultType": "complete", "supportedVersions": [MODERN], "capabilities": {"tools": {}},
                  "instructions": INSTRUCTIONS, "ttlMs": 3600000, "cacheScope": "public"}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        result = tool_reply(params.get("name"), params.get("arguments", {}), call)
    else:
        return error_response(msg_id, -32601, "Method not found")
    if modern:
        result["_meta"] = META_SERVER
        if method in ("tools/list", "tools/call"):
            result["resultType"] = "complete"
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}

def error_response(msg_id, code, text):
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": text}}

def std_stream(stream, std_id, mode):
    if stream is not None:
        return stream.buffer
    # A Windows GUI-subsystem EXE has no Python stdio, but an MCP client passes pipe handles.
    import ctypes
    import msvcrt
    from ctypes import wintypes
    handle_api = ctypes.WinDLL("kernel32", use_last_error=True).GetStdHandle
    handle_api.argtypes, handle_api.restype = [wintypes.DWORD], wintypes.HANDLE
    handle = handle_api(std_id & 0xffffffff)
    if not handle or handle == ctypes.c_void_p(-1).value:
        raise OSError(tr('MCP --mcp は標準入出力を接続して実行してください'))
    flags = os.O_BINARY | (os.O_RDONLY if mode == "rb" else os.O_WRONLY)
    return os.fdopen(msvcrt.open_osfhandle(handle, flags), mode)

def serve_stdio():
    source = std_stream(sys.stdin, -10, "rb")
    sink = std_stream(sys.stdout, -11, "wb")
    while line := source.readline(LIMIT + 1):
        if len(line) > LIMIT:
            while line and not line.endswith(b"\n"):
                line = source.readline(LIMIT + 1)
            response = error_response(None, -32700, "Message too large")
        else:
            try:
                response = dispatch(json.loads(line))
            except (ValueError, UnicodeError, RecursionError):
                response = error_response(None, -32700, "Parse error")
        if response is not None:
            try:
                sink.write(encode(response) + b"\n")
                sink.flush()
            except BrokenPipeError:
                return
