"""Versioned scene format. Pixel values are palette indices (zero is transparent)."""

from .i18n import tr

import base64
import binascii
import json
import os
import re
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path

FORMAT = "dotpikouf.scene"
LEGACY_FORMAT = "totomori.scene"
VERSION = 2
MAX_SIZE = 512
MAX_FRAMES = 240
MAX_LAYERS = 32
MAX_TILES = 64
MAX_COLORS = 64
MAX_CEL_PIXELS = 64 * 1024 * 1024
MAX_FILE = 144 * 1024 * 1024
PALETTE = [
    "#101a35", "#172849", "#253b60", "#3b557a", "#637591", "#9792aa",
    "#c0a4ad", "#e5b7a8", "#ffe1ac", "#f3a57b", "#ba665f", "#814c60",
    "#55374f", "#312a45", "#11283a", "#193d49", "#205255", "#31716a",
    "#529279", "#85ac83", "#b9c68b", "#e6d495", "#9a7561", "#655552",
    "#163347", "#1c455a", "#2d6274", "#4b7f8a", "#75a2a1", "#bcbdac",
    "#553d68", "#f8f1d8",
]
EFFECT_DEFAULTS = {
    "particles": {"enabled": False, "count": 28, "speed": 2, "color": 9, "seed": 42},
    "light": {"enabled": False, "x": 80, "y": 48, "radius": 19, "strength": 38},
    "water": {"enabled": False, "line": 70, "amplitude": 2, "opacity": 52, "color": 26},
}
EFFECT_LIMITS = {
    "particles": {"count": (1, 180), "speed": (0, 12), "color": (1, MAX_COLORS), "seed": (0, 65535)},
    "light": {"x": (0, MAX_SIZE - 1), "y": (0, MAX_SIZE - 1), "radius": (1, 256), "strength": (0, 100)},
    "water": {"line": (0, MAX_SIZE - 1), "amplitude": (0, 12), "opacity": (0, 100), "color": (1, MAX_COLORS)},
}
TRANSFORM_LIMITS = {"x": (-MAX_SIZE, MAX_SIZE), "y": (-MAX_SIZE, MAX_SIZE),
                    "opacity": (0, 100), "scale_x": (25, 400), "scale_y": (25, 400)}
COLOR_MODES = ("none", "grayscale", "sepia", "tint")
LAYER_EFFECT_DEFAULTS = {
    "motion": {"enabled": False, "samples": 4, "x": 4, "y": 0, "strength": 45, "follow_keys": True},
    "color": {"mode": "none", "strength": 75, "color": 1},
}

def effect_defaults(defaults):
    return {key: value.copy() for key, value in defaults.items()}

def number(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(tr('{0}: {1}〜{2} の整数を指定してください', name, low, high))
    return value

def named(value, limit=80):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(tr('名前は1〜{0}文字で指定してください', limit))
    return value.strip()

def boolean(value):
    if type(value) is not bool:
        raise ValueError(tr('true または false を指定してください'))
    return value

def hex_color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError(tr('色は #RRGGBB で指定してください'))
    return value.lower()

def rgb(value):
    return tuple(bytes.fromhex(value[1:]))

def new_id():
    return uuid.uuid4().hex[:12]

def runs(pixels):
    result = []
    for value in pixels:
        if result and result[-1][0] == value:
            result[-1][1] += 1
        else:
            result.append([value, 1])
    return result

def unruns(data, size, limit):
    if isinstance(data, dict):
        if data.get("encoding") != "base64" or not isinstance(data.get("data"), str):
            raise ValueError(tr('ピクセルデータのエンコードが無効です'))
        if len(data["data"]) != ((size + 2) // 3) * 4:
            raise ValueError(tr('ピクセルデータの長さが一致しません'))
        try:
            dense = base64.b64decode(data["data"], validate=True)
        except (binascii.Error, ValueError) as error:
            raise ValueError(tr('ピクセルデータが無効です')) from error
        if len(dense) != size or max(dense, default=0) > limit:
            raise ValueError(tr('ピクセルデータの色番号または長さが無効です'))
        return bytearray(dense)
    if not isinstance(data, list) or len(data) > size:
        raise ValueError(tr('ピクセルデータを読み込めません'))
    output = bytearray()
    for value, count in data:
        number(value, 0, limit, "palette index")
        number(count, 1, size - len(output), "run length")
        output.extend(bytes([value]) * count)
    if len(output) != size:
        raise ValueError(tr('ピクセルデータの長さが一致しません'))
    return output

def packed_pixels(pixels):
    # RLE remains readable for flat-color cels; dense images stay bounded on disk.
    result = []
    threshold = max(6, len(pixels) // 5)
    for value in pixels:
        if result and result[-1][0] == value:
            result[-1][1] += 1
        elif len(result) < threshold:
            result.append([value, 1])
        else:
            return {"encoding": "base64", "data": base64.b64encode(pixels).decode("ascii")}
    return result

def check_cel_budget(count, width, height):
    if count * width * height > MAX_CEL_PIXELS:
        raise ValueError(tr('作品内のセル容量の上限 (64 MiB) を超えています'))

@dataclass
class Tile:
    id: str
    name: str
    pixels: bytearray

@dataclass
class Layer:
    id: str
    name: str
    kind: str = "pixel"
    visible: bool = True
    locked: bool = False
    x: int = 0
    y: int = 0
    opacity: int = 100
    scale_x: int = 100
    scale_y: int = 100
    parallax: int = 0
    wrap: bool = False
    cels: dict = field(default_factory=dict)
    keys: dict = field(default_factory=dict)
    tiles: dict = field(default_factory=dict)
    effects: dict = field(default_factory=lambda: effect_defaults(LAYER_EFFECT_DEFAULTS))

    def cel(self, frame):
        here = max((i for i in self.cels if i <= frame), default=None)
        return self.cels[here] if here is not None else None

@dataclass
class Scene:
    name: str
    width: int
    height: int
    fps: int = 12
    frames: int = 48
    palette: list = field(default_factory=lambda: PALETTE.copy())
    tile_size: int = 8
    camera_x: int = 0
    camera_y: int = 0
    background: int = 0
    layers: list = field(default_factory=list)
    tiles: list = field(default_factory=list)
    effects: dict = field(default_factory=lambda: effect_defaults(EFFECT_DEFAULTS))

    def layer(self, layer_id):
        for layer in self.layers:
            if layer.id == layer_id:
                return layer
        raise ValueError(tr('レイヤーが見つかりません'))

    def tile(self, tile_id):
        for tile in self.tiles:
            if tile.id == tile_id:
                return tile
        raise ValueError(tr('タイルが見つかりません'))

    @property
    def grid(self):
        return ((self.width + self.tile_size - 1) // self.tile_size,
                (self.height + self.tile_size - 1) // self.tile_size)

def blank(name=tr('無題'), width=160, height=100, fps=12, frames=48, background=0):
    scene = Scene(named(name), number(width, 16, MAX_SIZE, "width"), number(height, 16, MAX_SIZE, "height"))
    scene.fps = number(fps, 1, 20, "fps")
    scene.frames = number(frames, 1, MAX_FRAMES, "frames")
    scene.background = number(background, 0, len(scene.palette), "background")
    scene.layers.append(Layer(new_id(), tr('レイヤー 1'), cels={0: bytearray(width * height)}))
    scene.effects["light"].update(x=width // 2, y=height // 2)
    scene.effects["water"]["line"] = height * 3 // 4
    return scene

def transform_values(values):
    if not isinstance(values, dict) or not values or set(values) - TRANSFORM_LIMITS.keys():
        raise ValueError(tr('変形は x・y・opacity・scale_x・scale_y を指定してください'))
    return {key: number(val, *TRANSFORM_LIMITS[key], key) for key, val in values.items()}

def validate_layer_effect(scene, effect, values):
    if effect not in LAYER_EFFECT_DEFAULTS or not isinstance(values, dict) or set(values) - LAYER_EFFECT_DEFAULTS[effect].keys():
        raise ValueError(tr('レイヤー効果または設定項目が無効です'))
    limits = {"samples": (2, 8), "x": (-64, 64), "y": (-64, 64),
              "strength": (0, 100), "color": (1, len(scene.palette))}
    output = {}
    for key, value in values.items():
        if key in ("enabled", "follow_keys"):
            output[key] = boolean(value)
        elif key == "mode":
            if value not in COLOR_MODES:
                raise ValueError(tr('色効果の種類が無効です'))
            output[key] = value
        else:
            output[key] = number(value, *limits[key], key)
    return output

def validate_effect(scene, name, values):
    if name not in EFFECT_DEFAULTS or not isinstance(values, dict) or set(values) - EFFECT_DEFAULTS[name].keys():
        raise ValueError(tr('効果または設定項目が無効です'))
    result = {}
    bounds = EFFECT_LIMITS[name]
    for key, val in values.items():
        if key == "enabled":
            result[key] = boolean(val)
            continue
        low, high = bounds[key]
        high = {"x": scene.width - 1, "y": scene.height - 1,
                "line": scene.height - 1, "color": len(scene.palette)}.get(key, high)
        result[key] = number(val, low, high, key)
    return result

def to_doc(scene):
    return {
        "format": FORMAT, "version": VERSION, "name": scene.name, "width": scene.width, "height": scene.height,
        "fps": scene.fps, "frames": scene.frames, "palette": scene.palette, "tile_size": scene.tile_size,
        "background": scene.background,
        "camera": {"x": scene.camera_x, "y": scene.camera_y},
        "effects": scene.effects,
        "tiles": [{"id": t.id, "name": t.name, "pixels": packed_pixels(t.pixels)} for t in scene.tiles],
        "layers": [
            {"id": l.id, "name": l.name, "kind": l.kind, "visible": l.visible, "locked": l.locked,
             "x": l.x, "y": l.y, "opacity": l.opacity, "parallax": l.parallax, "wrap": l.wrap,
             "scale_x": l.scale_x, "scale_y": l.scale_y, "effects": l.effects,
             "keys": [{"frame": f, **v} for f, v in sorted(l.keys.items())],
             "cels": [{"frame": f, "pixels": packed_pixels(v)} for f, v in sorted(l.cels.items())],
             "tiles": [[x, y, t] for (x, y), t in sorted(l.tiles.items())]}
            for l in scene.layers
        ],
    }

def migrate(doc):
    if not isinstance(doc, dict) or doc.get("format") not in (FORMAT, LEGACY_FORMAT):
        raise ValueError(tr('DotPikoufのプロジェクトではありません'))
    version = doc.get("version")
    if doc["format"] == LEGACY_FORMAT and type(version) is int and version == 1:
        return {**doc, "format": FORMAT, "version": VERSION}
    if doc["format"] != FORMAT or type(version) is not int or version != VERSION:
        raise ValueError(tr('このプロジェクトの形式 v{0} は未対応です', version))
    return doc

def from_doc(doc):
    doc = migrate(doc)
    scene = blank(doc["name"], doc["width"], doc["height"])
    scene.fps = number(doc["fps"], 1, 20, "fps")
    scene.frames = number(doc["frames"], 1, MAX_FRAMES, "frames")
    palette = doc["palette"]
    if not isinstance(palette, list) or not 1 <= len(palette) <= MAX_COLORS:
        raise ValueError(tr('パレットの色数が無効です'))
    scene.palette = [hex_color(color) for color in palette]
    scene.background = number(doc.get("background", 0), 0, len(palette), "background")
    for values in scene.effects.values():
        if "color" in values:
            values["color"] = min(values["color"], len(palette))
    scene.tile_size = number(doc.get("tile_size", 8), 4, 32, "tile_size")
    for axis in ("x", "y"):
        setattr(scene, "camera_" + axis, number(doc.get("camera", {}).get(axis, 0), -128, 128, "camera"))
    for name, values in doc.get("effects", {}).items():
        changes = validate_effect(scene, name, values)
        scene.effects[name].update(changes)

    scene.tiles = []
    used = set()
    tiles = doc.get("tiles", [])
    if not isinstance(tiles, list) or len(tiles) > MAX_TILES:
        raise ValueError(tr('タイル数が無効です'))
    for data in tiles:
        tile_id = named(data["id"], 40)
        if tile_id in used:
            raise ValueError(tr('タイルIDが重複しています'))
        used.add(tile_id)
        pixels = unruns(data["pixels"], scene.tile_size ** 2, len(palette))
        scene.tiles.append(Tile(tile_id, named(data["name"]), pixels))

    grid_w, grid_h = scene.grid
    layers = doc["layers"]
    if not isinstance(layers, list) or not 1 <= len(layers) <= MAX_LAYERS:
        raise ValueError(tr('レイヤー数が無効です'))
    check_cel_budget(sum(len(data.get("cels", [])) for data in layers), scene.width, scene.height)
    scene.layers = []
    layer_ids = set()
    for data in layers:
        layer = Layer(named(data["id"], 40), named(data["name"]), data.get("kind", "pixel"))
        if layer.kind not in ("pixel", "tile") or layer.id in layer_ids:
            raise ValueError(tr('レイヤーの種類またはIDが無効です'))
        layer_ids.add(layer.id)
        layer.visible = boolean(data.get("visible", True))
        layer.locked = boolean(data.get("locked", False))
        layer.wrap = boolean(data.get("wrap", False))
        layer.parallax = number(data.get("parallax", 0), -200, 200, "parallax")
        for key, value in transform_values({k: data.get(k, getattr(layer, k)) for k in TRANSFORM_LIMITS}).items():
            setattr(layer, key, value)
        for effect, values in data.get("effects", {}).items():
            layer.effects[effect].update(validate_layer_effect(scene, effect, values))
        for key in data.get("keys", []):
            frame = number(key["frame"], 0, scene.frames - 1, "frame")
            if frame in layer.keys:
                raise ValueError(tr('変形キーのフレームが重複しています'))
            layer.keys[frame] = transform_values({k: v for k, v in key.items() if k != "frame"})
        if layer.kind == "pixel":
            for cel in data.get("cels", []):
                frame = number(cel["frame"], 0, scene.frames - 1, "frame")
                if frame in layer.cels:
                    raise ValueError(tr('セルのフレームが重複しています'))
                layer.cels[frame] = unruns(cel["pixels"], scene.width * scene.height, len(palette))
        else:
            for x, y, tile_id in data.get("tiles", []):
                number(x, 0, grid_w - 1, "tile x")
                number(y, 0, grid_h - 1, "tile y")
                if tile_id not in used:
                    raise ValueError(tr('タイル配置先のIDが無効です'))
                layer.tiles[x, y] = tile_id
        scene.layers.append(layer)
    return scene

def save_scene(path, scene):
    path = Path(path)
    fd, scratch = tempfile.mkstemp(prefix=".dotpikouf-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(to_doc(scene), stream, ensure_ascii=False, separators=(",", ":"))
            stream.write("\n")
        os.replace(scratch, path)
    finally:
        if os.path.exists(scratch):
            os.unlink(scratch)

def read_scene(path):
    with Path(path).open("rb") as stream:
        content = stream.read(MAX_FILE + 1)
    if len(content) > MAX_FILE:
        raise ValueError(tr('プロジェクトファイルが大きすぎます'))
    try:
        return from_doc(json.loads(content))
    except (AttributeError, KeyError, TypeError, IndexError, RecursionError) as error:
        raise ValueError(tr('プロジェクトファイルの構造が無効です')) from error
