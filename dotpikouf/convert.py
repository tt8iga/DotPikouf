"""Palette-preserving image-to-pixel conversion and import helpers."""

from .i18n import tr

from PIL import Image, ImageFilter, ImageOps

from .model import boolean, number, rgb
from .render import put_indexed

MAX_INPUT_PIXELS = 32 * 1024 * 1024

def load_image(path):
    with Image.open(path) as image:
        if image.width * image.height > MAX_INPUT_PIXELS:
            raise ValueError(tr('入力画像は約3200万画素までです'))
        return ImageOps.exif_transpose(image).convert("RGBA")

def quantized_rgba(image, scene, dither=False):
    rgba = image.convert("RGBA")
    colors = list(map(rgb, scene.palette))
    fixed = Image.new("P", (1, 1))
    fixed.putpalette([channel for value in colors + [colors[0]] * (256-len(colors)) for channel in value])
    quantized = rgba.convert("RGB").quantize(palette=fixed, dither=Image.Dither.FLOYDSTEINBERG if dither else Image.Dither.NONE)
    # The padding repeats index 0's RGB. Map every padding entry back to scene color 1.
    indices = Image.frombytes("L", rgba.size, quantized.tobytes())
    indices = indices.point(list(range(1, len(colors)+1)) + [1] * (256-len(colors)))
    alpha = rgba.getchannel("A").point([0] * 128 + [255] * 128)
    return Image.composite(indices, Image.new("L", rgba.size), alpha)

def pixelate(image, scene, block=3, detail=30, dither=False, fit="contain"):
    block = number(block, 1, 32, "block")
    detail = number(detail, 0, 100, "detail")
    dither = boolean(dither)
    if fit not in ("contain", "cover"):
        raise ValueError(tr('画像の収め方が無効です'))
    target = scene.width, scene.height
    work = (max(1, (scene.width+block-1)//block), max(1, (scene.height+block-1)//block))
    image = image.convert("RGBA")
    if fit == "cover":
        low = ImageOps.fit(image, work, method=Image.Resampling.LANCZOS)
        if not detail:
            low = ImageOps.fit(image, work, method=Image.Resampling.BOX)
    else:
        ratio = min(work[0] / image.width, work[1] / image.height)
        fit_size = tuple(max(1, round(value * ratio)) for value in image.size)
        reduced = image.resize(fit_size, Image.Resampling.BOX)
        low = Image.new("RGBA", work)
        low.paste(reduced, ((work[0]-reduced.width)//2, (work[1]-reduced.height)//2))
        if detail:
            crisp = image.resize(fit_size, Image.Resampling.LANCZOS)
            low.paste(Image.blend(reduced, crisp, detail/100), ((work[0]-crisp.width)//2, (work[1]-crisp.height)//2))
    if detail:
        tuned = low.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1, percent=detail * 2, threshold=3))
        tuned.putalpha(low.getchannel("A"))
        low = tuned
    index = quantized_rgba(low, scene, dither)
    return index.resize(target, Image.Resampling.NEAREST)

def preview_pixelated(image, scene, **options):
    indexed = pixelate(image, scene, **options)
    return put_indexed(indexed.convert("P"), scene)
