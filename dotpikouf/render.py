"""Deterministic, palette-indexed compositor shared by preview and exports."""

from bisect import bisect_left
from dataclasses import dataclass
from functools import lru_cache
from math import cos, pi, sin
from random import Random

from PIL import Image, ImageChops, ImageDraw, ImageOps

from .model import TRANSFORM_LIMITS, rgb

TAU = pi * 2
BAYER = (
    (0, 8, 2, 10), (12, 4, 14, 6),
    (3, 11, 1, 9), (15, 7, 13, 5),
)
def transform(scene, layer, frame):
    values = {}
    for key in TRANSFORM_LIMITS:
        stops = sorted((i, props[key]) for i, props in layer.keys.items() if key in props)
        if not stops:
            values[key] = getattr(layer, key)
            continue
        if len(stops) == 1:
            values[key] = stops[0][1]
            continue
        previous = next(((i, v) for i, v in reversed(stops) if i <= frame), (stops[-1][0] - scene.frames, stops[-1][1]))
        following = next(((i, v) for i, v in stops if i > frame), (stops[0][0] + scene.frames, stops[0][1]))
        i, first = previous
        j, last = following
        values[key] = round(first + (last - first) * (frame - i) / (j - i))
    return values

@dataclass(frozen=True)
class Pose:
    x: int
    y: int
    opacity: int
    width: int
    height: int

    def local(self, x, y, width, height, wrap):
        x, y = x - self.x, y - self.y
        if wrap:
            x, y = x % self.width, y % self.height
        if not (0 <= x < self.width and 0 <= y < self.height):
            return None
        return axis_pixels(width, self.width)[x], axis_pixels(height, self.height, vertical=True)[y]

    def axis_boundary(self, index, source_length, vertical=False):
        length = self.height if vertical else self.width
        return bisect_left(axis_pixels(source_length, length, vertical), index)

@lru_cache(maxsize=384)
def axis_pixels(source_length, length, vertical=False):
    # Sample the same nearest-neighbor boundaries as Pillow, including half-pixel ties.
    if source_length == length:
        return tuple(range(length))
    source = Image.new("I", (1,source_length) if vertical else (source_length,1))
    source.putdata(list(range(source_length)))
    target = (1,length) if vertical else (length,1)
    return tuple(source.resize(target, Image.Resampling.NEAREST).get_flattened_data())

def layer_pose(scene, layer, frame):
    frame %= scene.frames
    values = transform(scene, layer, frame)
    phase = sin(TAU * frame / scene.frames)
    shift = [round(phase * amplitude * layer.parallax / 100) for amplitude in (scene.camera_x, scene.camera_y)]
    return Pose(values["x"] + shift[0], values["y"] + shift[1], values["opacity"],
                max(1, round(scene.width * values["scale_x"] / 100)),
                max(1, round(scene.height * values["scale_y"] / 100)))

def put_indexed(image, scene):
    result = image.copy()
    result.putpalette([0, 0, 0] + [part for color in scene.palette for part in rgb(color)])
    result.info["transparency"] = 0
    return result

@lru_cache(maxsize=96)
def pattern(width, height, level, ox=0, oy=0):
    row = [bytes(255 if BAYER[y][(x+ox) % 4] < level else 0 for x in range(width)) for y in range(4)]
    return Image.frombytes("L", (width, height), b"".join(row[(y+oy) % 4] for y in range(height)))

def mask_of(image):
    return image.point([0] + [255] * 255)

def stamp(dst, source, position, opacity=100):
    if opacity <= 0:
        return
    x, y = position
    left, top = max(0,-x), max(0,-y)
    right, bottom = min(source.width,dst.width-x), min(source.height,dst.height-y)
    if right <= left or bottom <= top:
        return
    if (left,top,right,bottom) != (0,0,source.width,source.height):
        source = source.crop((left,top,right,bottom))
        position = (x+left,y+top)
    mask = mask_of(source)
    if opacity < 100:
        pattern_mask = pattern(*source.size, round(opacity * 16 / 100), left % 4, top % 4)
        mask = ImageChops.multiply(mask, pattern_mask)
    dst.paste(source, position, mask)

def make_tiles(scene):
    size = (scene.tile_size, scene.tile_size)
    return {t.id: Image.frombytes("L", size, bytes(t.pixels)) for t in scene.tiles}

def layer_pixels(scene, layer, frame, tile_images):
    size = (scene.width, scene.height)
    if layer.kind == "pixel":
        p = layer.cel(frame)
        return Image.frombytes("L", size, bytes(p)) if p is not None else None
    if not layer.tiles:
        return None
    image = Image.new("L", size)
    n = scene.tile_size
    for (x, y), tile_id in layer.tiles.items():
        image.paste(tile_images[tile_id], (x * n, y * n))
    return image

def nearest(palette, pixel):
    r, g, b = pixel
    return min(range(len(palette)), key=lambda i: (palette[i][0]-r)**2 + (palette[i][1]-g)**2 + (palette[i][2]-b)**2) + 1

@lru_cache(maxsize=128)
def layer_color_map(colors, mode, strength, index):
    palette = tuple(map(rgb, colors))
    tint = palette[index - 1]
    result = [0]
    for r, g, b in palette:
        light = (299*r + 587*g + 114*b) // 1000
        if mode == "grayscale":
            adjusted = (light, light, light)
        elif mode == "sepia":
            adjusted = (min(255, light + 35), min(255, light + 13), max(0, light - 30))
        else:
            adjusted = tint
        result.append(nearest(palette, tuple((a*(100-strength) + b*strength)//100
                                              for a,b in zip((r,g,b), adjusted))))
    return result + [0] * (255 - len(palette))

def place_layer(target, source, pose, wrap):
    if pose.opacity <= 0:
        return
    size = pose.width, pose.height
    if source.size != size:
        source = source.resize(size, Image.Resampling.NEAREST)
    if wrap:
        for y in range(pose.y % pose.height - pose.height, target.height, pose.height):
            for x in range(pose.x % pose.width - pose.width, target.width, pose.width):
                if x + pose.width > 0 and y + pose.height > 0:
                    stamp(target, source, (x, y), pose.opacity)
    else:
        stamp(target, source, (pose.x, pose.y), pose.opacity)

def compose_layer(target, scene, layer, frame, source):
    color = layer.effects["color"]
    if color["mode"] != "none" and color["strength"]:
        source = source.point(layer_color_map(tuple(scene.palette), color["mode"], color["strength"], color["color"]))
    pose = layer_pose(scene, layer, frame)
    motion = layer.effects["motion"]
    if motion["enabled"] and motion["strength"]:
        samples = motion["samples"]
        trail = [layer_pose(scene, layer, frame - i) for i in range(1, samples + 1)] if motion["follow_keys"] else []
        follows = any((past.x, past.y, past.width, past.height) != (pose.x, pose.y, pose.width, pose.height) for past in trail)
        for i in range(samples, 0, -1):
            opacity = round(pose.opacity * motion["strength"] * (samples + 1 - i) / (100 * samples))
            if follows:
                past = trail[i-1]
                ghost = Pose(past.x, past.y, opacity, past.width, past.height)
            else:
                ghost = Pose(pose.x-round(motion["x"]*i/samples), pose.y-round(motion["y"]*i/samples),
                             opacity, pose.width, pose.height)
            if (ghost.x,ghost.y,ghost.width,ghost.height) != (pose.x,pose.y,pose.width,pose.height):
                place_layer(target, source, ghost, layer.wrap)
    place_layer(target, source, pose, layer.wrap)

def layer_image(scene, layer, frame, rendered=False):
    frame %= scene.frames
    result = Image.new("L", (scene.width, scene.height))
    source = layer_pixels(scene, layer, frame, make_tiles(scene) if layer.kind == "tile" else {})
    if source is not None:
        if rendered:
            compose_layer(result, scene, layer, frame, source)
        else:
            result = source
    return put_indexed(result.convert("P"), scene)

@lru_cache(maxsize=128)
def remap(colors, target, amount):
    palette = tuple(map(rgb, colors))
    return [0] + [nearest(palette, tuple((a * (100-amount) + b * amount) // 100 for a, b in zip(color, target)))
                  for color in palette] + [0] * (255 - len(palette))

def draw_light(image, scene, frame):
    cfg = scene.effects["light"]
    if not cfg["enabled"] or not cfg["strength"]:
        return
    x, y, radius = cfg["x"], cfg["y"], cfg["radius"]
    d = ImageDraw.Draw(mask := Image.new("L", image.size))
    for i in range(1, 5):
        r = radius * (5 - i) // 4
        d.ellipse((x - r, y - r, x + r, y + r), fill=i)
    pulse = (0.87 + 0.13 * cos(TAU * frame * 2 / scene.frames))
    for i in range(1, 5):
        lut = remap(tuple(scene.palette), (255, 203, 128), round(cfg["strength"] * pulse * i / 4))
        image.paste(image.point(lut), (0, 0), mask.point([255 if j == i else 0 for j in range(256)]))

def draw_water(image, scene, frame):
    cfg = scene.effects["water"]
    if not cfg["enabled"] or not cfg["opacity"] or not cfg["line"]:
        return
    y = cfg["line"]
    depth = min(scene.height - y, y)
    reflection = ImageOps.flip(image.crop((0, y - depth, scene.width, y)))
    colors = tuple(scene.palette)
    water = rgb(colors[cfg["color"] - 1])
    cycle = TAU * frame / scene.frames
    for i in range(depth):
        src = reflection.crop((0, i, scene.width, i + 1))
        if not src.getbbox():
            continue
        tint = 48 + i * 32 // max(depth, 1)
        src = src.point(remap(colors, water, tint))
        dx = round(cfg["amplitude"] * sin(i * 1.7 + cycle * 2))
        opacity = round(cfg["opacity"] * (1 - i / max(depth, 1) * .76))
        offset = ImageChops.offset(src, dx, 0)
        if i % 2:
            offset = ImageChops.offset(offset, 1, 0)
        if opacity:
            base = mask_of(offset)
            texture = pattern(scene.width, 4, round(opacity * 16 / 100)).crop((0, i % 4, scene.width, i % 4 + 1))
            image.paste(offset, (0, y + i), ImageChops.multiply(base, texture))

@lru_cache(maxsize=64)
def particles(seed, count):
    rng = Random(seed)
    return tuple((rng.random(), rng.random(), rng.random(), rng.random(), rng.random()) for _ in range(count))

def draw_particles(image, scene, frame):
    cfg = scene.effects["particles"]
    if not cfg["enabled"]:
        return
    theta = TAU * frame / scene.frames
    d = ImageDraw.Draw(image)
    for xf, yf, a, b, phase in particles(cfg["seed"], cfg["count"]):
        angle = theta + phase * TAU
        if cos(angle * (1 + int(a * 3))) < -.5:
            continue
        x = round(xf * scene.width + sin(angle) * (1 + b * 2) * cfg["speed"]) % scene.width
        y = round((.18 + .76 * yf) * scene.height + cos(angle) * (1 + a * 2) * cfg["speed"]) % scene.height
        d.point((x, y), fill=cfg["color"])
        if cos(angle) > .88 and a > .84:
            d.line((x - 1, y, x + 1, y), fill=cfg["color"])
            d.line((x, y - 1, x, y + 1), fill=cfg["color"])

def render(scene, frame, overlay=None):
    actual = frame % scene.frames
    target = Image.new("L", (scene.width, scene.height), scene.background)
    tile_images = make_tiles(scene)
    for layer in scene.layers:
        if not layer.visible:
            continue
        source = overlay[1] if overlay and overlay[0] == layer.id else layer_pixels(scene, layer, actual, tile_images)
        if source is None:
            continue
        compose_layer(target, scene, layer, actual, source)
    draw_light(target, scene, actual)
    draw_water(target, scene, actual)
    draw_particles(target, scene, actual)
    return put_indexed(target.convert("P"), scene)

def import_indexed(image, scene):
    image = image.convert("RGBA")
    # PNGs keep their pixel grid. Overflow is clipped on the right and bottom.
    result = bytearray(scene.width * scene.height)
    colors = tuple(map(rgb, scene.palette))
    width = min(scene.width, image.width)
    height = min(scene.height, image.height)
    @lru_cache(maxsize=4096)
    def palette_index(color):
        return nearest(colors, color)
    for y in range(height):
        for x in range(width):
            r, g, b, a = image.getpixel((x, y))
            if a >= 128:
                result[y * scene.width + x] = palette_index((r, g, b))
    return result
