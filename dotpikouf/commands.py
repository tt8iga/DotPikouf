"""Validated scene commands and one shared Undo/Redo history."""

from .i18n import tr

from collections import deque
from copy import deepcopy
from dataclasses import dataclass, replace
from secrets import randbits

from .model import (
    Layer, MAX_COLORS, MAX_FRAMES, MAX_LAYERS, MAX_SIZE, MAX_TILES, TRANSFORM_LIMITS, Tile,
    boolean, check_cel_budget, hex_color, named, new_id, number, transform_values, unruns, validate_effect, validate_layer_effect,
)

def buffers(scene):
    for layer in scene.layers:
        yield from layer.cels.values()
    for tile in scene.tiles:
        yield tile.pixels

def snapshot(scene):
    # Commands replace pixel buffers, which makes them safe to share between snapshots.
    return deepcopy(scene, {id(buf): buf for buf in buffers(scene)})

def line(x0, y0, x1, y1):
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    while True:
        yield x0, y0
        if (x0, y0) == (x1, y1):
            break
        twice = 2 * err
        if twice >= dy:
            err += dy
            x0 += sx
        if twice <= dx:
            err += dx
            y0 += sy

def fill(pixels, width, height, x, y, color):
    original = pixels[y * width + x]
    if original == color:
        return
    pending = deque([(x, y)])
    pixels[y * width + x] = color
    while pending:
        x, y = pending.popleft()
        for xx, yy in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            pos = yy * width + xx
            if 0 <= xx < width and 0 <= yy < height and pixels[pos] == original:
                pixels[pos] = color
                pending.append((xx, yy))

def editable(scene, cmd, kind=None):
    layer = scene.layer(cmd["layer"])
    if layer.locked:
        raise ValueError(tr('レイヤーのロックを解除してください'))
    if kind is not None and layer.kind != kind:
        raise ValueError(tr('この操作に対応するレイヤーを選択してください'))
    return layer

def frame_number(scene, value):
    return number(value, 0, scene.frames - 1, "frame")

def coordinate_list(points, width, height):
    if not isinstance(points, list) or not 1 <= len(points) <= MAX_SIZE ** 2:
        raise ValueError(tr('座標を1つ以上指定してください'))
    return [(number(x, 0, width - 1, "x"), number(y, 0, height - 1, "y")) for x, y in points]

def resized(pixels, old_w, old_h, width, height):
    target = bytearray(width * height)
    copy_w = min(width, old_w)
    for y in range(min(old_h, height)):
        target[y * width:y * width + copy_w] = pixels[y * old_w:y * old_w + copy_w]
    return target

def scene_settings(scene, cmd):
    updates = cmd["values"]
    known = {"name", "width", "height", "fps", "frames", "camera_x", "camera_y", "background"}
    if not isinstance(updates, dict) or set(updates) - known:
        raise ValueError(tr('プロジェクト設定が無効です'))
    old_w, old_h = scene.width, scene.height
    limits = {"width": (16, MAX_SIZE), "height": (16, MAX_SIZE), "fps": (1, 20),
              "frames": (1, MAX_FRAMES), "camera_x": (-128, 128), "camera_y": (-128, 128),
              "background": (0, len(scene.palette))}
    for key, value in updates.items():
        setattr(scene, key, named(value) if key == "name" else number(value, *limits[key], key))
    check_cel_budget(sum(f < scene.frames for layer in scene.layers for f in layer.cels), scene.width, scene.height)
    if (old_w, old_h) != (scene.width, scene.height):
        gw, gh = scene.grid
        for layer in scene.layers:
            layer.cels = {f: resized(pixels, old_w, old_h, scene.width, scene.height) for f, pixels in layer.cels.items() if f < scene.frames}
            layer.tiles = {(x, y): tile for (x, y), tile in layer.tiles.items() if x < gw and y < gh}
        scene.effects["light"]["x"] = min(scene.effects["light"]["x"], scene.width - 1)
        scene.effects["light"]["y"] = min(scene.effects["light"]["y"], scene.height - 1)
        scene.effects["water"]["line"] = min(scene.effects["water"]["line"], scene.height - 1)
    for layer in scene.layers:
        layer.cels = {f: pixels for f, pixels in layer.cels.items() if f < scene.frames}
        layer.keys = {f: values for f, values in layer.keys.items() if f < scene.frames}

def add_layer(scene, cmd):
    if len(scene.layers) >= MAX_LAYERS:
        raise ValueError(tr('レイヤーは最大{0}枚です', MAX_LAYERS))
    kind = cmd.get("kind", "pixel")
    if kind not in ("pixel", "tile"):
        raise ValueError(tr('kind は pixel または tile を指定してください'))
    layer_id = named(cmd["id"], 40) if "id" in cmd else new_id()
    if any(layer.id == layer_id for layer in scene.layers):
        raise ValueError(tr('レイヤーIDが重複しています'))
    layer = Layer(layer_id, named(cmd["name"]), kind)
    position = cmd.get("at", len(scene.layers))
    number(position, 0, len(scene.layers), "at")
    scene.layers.insert(position, layer)
    if kind == "pixel":
        layer.cels[0] = bytearray(scene.width * scene.height)
    return layer.id

def set_layer(scene, cmd):
    layer = scene.layer(cmd["layer"])
    updates = cmd["values"]
    known = {"name", "visible", "locked", "parallax", "wrap", *TRANSFORM_LIMITS}
    if not isinstance(updates, dict) or set(updates) - known:
        raise ValueError(tr('レイヤー設定が無効です'))
    for key, value in updates.items():
        if key in ("visible", "locked", "wrap"):
            value = boolean(value)
        elif key == "name":
            value = named(value)
        elif key == "parallax":
            value = number(value, -200, 200, key)
        else:
            value = transform_values({key: value})[key]
        setattr(layer, key, value)

def remove_layer(scene, cmd):
    layer = editable(scene, cmd)
    if len(scene.layers) == 1:
        raise ValueError(tr('少なくとも1枚のレイヤーが必要です'))
    scene.layers.remove(layer)

def move_layer(scene, cmd):
    layer = scene.layer(cmd["layer"])
    index = number(cmd["at"], 0, len(scene.layers) - 1, "at")
    scene.layers.remove(layer)
    scene.layers.insert(index, layer)

def duplicate_layer(scene, cmd):
    if len(scene.layers) >= MAX_LAYERS:
        raise ValueError(tr('レイヤーは最大{0}枚です', MAX_LAYERS))
    layer = scene.layer(cmd["layer"])
    name = named(cmd.get("name", tr('{0} コピー', layer.name[:74])))
    duplicate = replace(layer, id=new_id(), name=name, locked=False, cels=layer.cels.copy(),
                        keys=deepcopy(layer.keys), tiles=layer.tiles.copy(), effects=deepcopy(layer.effects))
    scene.layers.insert(scene.layers.index(layer) + 1, duplicate)
    return duplicate.id

def set_layer_effect(scene, cmd):
    layer = editable(scene, cmd)
    name = cmd["effect"]
    values = validate_layer_effect(scene, name, cmd["values"])
    layer.effects[name].update(values)

def paint(scene, cmd):
    layer = editable(scene, cmd, "pixel")
    width, height = scene.width, scene.height
    frame = frame_number(scene, cmd["frame"])
    points = coordinate_list(cmd["points"], width, height)
    color = number(cmd["color"], 0, len(scene.palette), "color")
    mode = cmd.get("mode", "pixels")
    previous = layer.cel(frame)
    pixels = bytearray(previous) if previous is not None else bytearray(width * height)
    if mode == "fill":
        fill(pixels, width, height, *points[0], color)
    elif mode in ("pixels", "line"):
        if mode == "line":
            if len(points) != 2:
                raise ValueError(tr('直線の始点と終点を指定してください'))
            points = line(*points[0], *points[1])
        for x, y in points:
            pixels[y * width + x] = color
    else:
        raise ValueError(tr('描画モードが無効です'))
    if previous != pixels:
        layer.cels[frame] = pixels

def set_cel(scene, cmd):
    layer = editable(scene, cmd, "pixel")
    frame = frame_number(scene, cmd["frame"])
    mode = cmd.get("mode", "hold")
    if mode == "remove":
        layer.cels.pop(frame, None)
    elif mode == "blank":
        layer.cels[frame] = bytearray(scene.width * scene.height)
    elif mode == "hold":
        existing = layer.cel(frame)
        layer.cels[frame] = existing if existing is not None else bytearray(scene.width * scene.height)
    else:
        raise ValueError(tr('セルのモードが無効です'))

def import_cel(scene, cmd):
    layer = editable(scene, cmd, "pixel")
    frame = frame_number(scene, cmd["frame"])
    pixels = cmd["pixels"]
    if not isinstance(pixels, (bytes, bytearray)) or len(pixels) != scene.width * scene.height or max(pixels, default=0) > len(scene.palette):
        raise ValueError(tr('読み込む画像のピクセルデータが無効です'))
    layer.cels[frame] = bytearray(pixels)

def paste_pixels(scene, cmd):
    layer = editable(scene, cmd, "pixel")
    frame = frame_number(scene, cmd["frame"])
    w, h = scene.width, scene.height
    x = number(cmd["x"], 0, w - 1, "x")
    y = number(cmd["y"], 0, h - 1, "y")
    width = number(cmd["width"], 1, MAX_SIZE, "width")
    height = number(cmd["height"], 1, MAX_SIZE, "height")
    source = cmd["pixels"]
    if isinstance(source, (bytes, bytearray)):
        if len(source) != width * height or max(source, default=0) > len(scene.palette):
            raise ValueError(tr('貼り付ける画像の色番号または長さが無効です'))
    else:
        source = unruns(source, width * height, len(scene.palette))
    keep = boolean(cmd.get("keep_under_transparency", True))
    previous = layer.cel(frame)
    target = bytearray(previous) if previous is not None else bytearray(w*h)
    line_width = min(width, w-x)
    for row in range(min(height, h-y)):
        at = (y+row)*w+x
        values = source[row*width:row*width+line_width]
        if keep:
            for column, index in enumerate(values):
                if index:
                    target[at+column] = index
        else:
            target[at:at+line_width] = values
    if target != previous and (previous is not None or any(target)):
        layer.cels[frame] = target

def set_key(scene, cmd):
    layer = editable(scene, cmd)
    frame = frame_number(scene, cmd["frame"])
    values = cmd.get("values")
    if values is None:
        layer.keys.pop(frame, None)
    else:
        layer.keys[frame] = {**layer.keys.get(frame, {}), **transform_values(values)}

def palette_set(scene, cmd):
    index = number(cmd["index"], 1, min(len(scene.palette) + 1, MAX_COLORS), "index")
    color = hex_color(cmd["color"])
    if index > len(scene.palette):
        scene.palette.append(color)
    else:
        scene.palette[index - 1] = color

def tile_set(scene, cmd):
    name = named(cmd["name"])
    size = scene.tile_size ** 2
    values = cmd["pixels"]
    if not isinstance(values, list) or len(values) != size:
        raise ValueError(tr('タイルには{0}画素を行順で指定してください', size))
    pixels = bytearray(number(v, 0, len(scene.palette), "palette index") for v in values)
    tile_id = cmd.get("tile")
    if tile_id is not None:
        tile = scene.tile(tile_id)
        tile.name = name
        tile.pixels = pixels
        return tile.id
    if len(scene.tiles) >= MAX_TILES:
        raise ValueError(tr('タイルは最大{0}枚です', MAX_TILES))
    tile = Tile(new_id(), name, pixels)
    scene.tiles.append(tile)
    return tile.id

def tile_remove(scene, cmd):
    tile = scene.tile(cmd["tile"])
    scene.tiles.remove(tile)
    for layer in scene.layers:
        layer.tiles = {pos: value for pos, value in layer.tiles.items() if value != tile.id}

def tile_size(scene, cmd):
    if scene.tiles:
        raise ValueError(tr('タイルがある間はタイルサイズを変更できません'))
    scene.tile_size = number(cmd["size"], 4, 32, "tile_size")

def tile_paint(scene, cmd):
    layer = editable(scene, cmd, "tile")
    points = coordinate_list(cmd["points"], *scene.grid)
    tile = cmd.get("tile")
    if tile is not None:
        scene.tile(tile)
    for point in points:
        if tile is None:
            layer.tiles.pop(point, None)
        else:
            layer.tiles[point] = tile

def set_effect(scene, cmd):
    name = cmd["effect"]
    values = validate_effect(scene, name, cmd["values"])
    scene.effects[name].update(values)

COMMANDS = {
    "scene.set": scene_settings, "layer.add": add_layer, "layer.set": set_layer,
    "layer.remove": remove_layer, "layer.move": move_layer, "pixel.paint": paint,
    "cel.set": set_cel, "key.set": set_key, "palette.set": palette_set, "tile.set": tile_set,
    "tile.remove": tile_remove, "tile.size": tile_size, "tile.paint": tile_paint, "effect.set": set_effect,
    "layer.duplicate": duplicate_layer, "layer.effect": set_layer_effect, "pixel.paste": paste_pixels,
}
LABELS = {
    "scene.set": "作品設定", "layer.add": "レイヤー追加", "layer.set": "レイヤー設定",
    "layer.remove": "レイヤー削除", "layer.move": "レイヤー移動", "pixel.paint": "描画",
    "cel.set": "セル編集", "key.set": "変形キー", "palette.set": "パレット編集", "tile.set": "タイル編集",
    "tile.remove": "タイル削除", "tile.size": "タイル寸法", "tile.paint": "タイル配置", "effect.set": "効果設定",
    "layer.duplicate": "レイヤーを複製", "layer.effect": "レイヤー効果", "pixel.paste": "画像を貼り付け",
}

@dataclass
class Entry:
    scene: object
    label: str
    source: str

class History:
    def __init__(self, scene):
        self.scene = scene
        self.revision = randbits(48)
        self.back = []
        self.forward = []

    def _advance(self):
        self.revision += 1

    def expect(self, revision):
        if type(revision) is not int or revision != self.revision:
            raise ValueError(tr('リビジョンが変わりました。現在: {0}。scene_context を再取得してください', self.revision))

    def apply(self, commands, label=None, source="UI", internal=False):
        if not isinstance(commands, list) or not 1 <= len(commands) <= 128:
            raise ValueError(tr('一度に1〜128件の編集を指定してください'))
        if label is not None:
            label = named(label)
        candidate = snapshot(self.scene)
        results = []
        for cmd in commands:
            if not isinstance(cmd, dict) or not isinstance(cmd.get("op"), str):
                raise ValueError(tr('操作には op が必要です'))
            operation = cmd["op"]
            handler = import_cel if internal and operation == "cel.import" else COMMANDS.get(operation)
            if handler is None:
                raise ValueError(tr('無効な操作: {0}', operation))
            try:
                results.append(handler(candidate, cmd))
            except (KeyError, TypeError, IndexError, OverflowError) as error:
                raise ValueError(tr('{0} の引数が無効です', operation)) from error
            check_cel_budget(sum(len(layer.cels) for layer in candidate.layers), candidate.width, candidate.height)
        if candidate == self.scene:
            return {"changed": False, "revision": self.revision, "results": results}
        label = label or tr(LABELS.get(commands[0]["op"], "編集"))
        self.back.append(Entry(self.scene, label, source))
        self.forward.clear()
        self.scene = candidate
        self._trim()
        self._advance()
        return {"changed": True, "revision": self.revision, "results": results}

    def _trim(self):
        self.back = self.back[-100:]
        known = {id(buf) for buf in buffers(self.scene)}
        total = sum(len(buf) for buf in {id(buf): buf for buf in buffers(self.scene)}.values())
        for index in range(len(self.back) - 1, -1, -1):
            for buf in buffers(self.back[index].scene):
                if id(buf) not in known:
                    known.add(id(buf))
                    total += len(buf)
            if total > 128 * 1024 ** 2 and index < len(self.back) - 1:
                self.back = self.back[index + 1:]
                return

    def replace(self, scene):
        self.scene = scene
        self.back.clear()
        self.forward.clear()
        self._advance()

    def step(self, redo=False):
        source, target = (self.forward, self.back) if redo else (self.back, self.forward)
        if not source:
            return {"changed": False, "revision": self.revision}
        entry = source.pop()
        target.append(Entry(self.scene, entry.label, entry.source))
        self.scene = entry.scene
        self._advance()
        return {"changed": True, "revision": self.revision, "label": entry.label, "source": entry.source}

    def context(self):
        def describe(entries):
            return [{"label": e.label, "source": e.source} for e in reversed(entries[-20:])]
        return {"revision": self.revision, "undo": describe(self.back), "redo": describe(self.forward)}
