"""PNG, looping GIF/APNG, and video export without external command-line programs."""

from .i18n import tr

import os
import struct
import tempfile
import zlib
from pathlib import Path

from PIL import GifImagePlugin, Image

from .model import number, rgb
from .render import render

FORMATS = ("png", "gif", "apng", "webm", "mp4")

def chunk(stream, kind, payload):
    stream.write(struct.pack(">I", len(payload)))
    stream.write(kind)
    stream.write(payload)
    stream.write(struct.pack(">I", zlib.crc32(payload, zlib.crc32(kind))))

def apng(path, frames, width, height, fps, count, palette):
    with path.open("wb") as stream:
        stream.write(b"\x89PNG\r\n\x1a\n")
        chunk(stream, b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0))
        chunk(stream, b"PLTE", bytes([0, 0, 0] + [part for color in palette for part in rgb(color)]))
        chunk(stream, b"tRNS", b"\x00")
        chunk(stream, b"acTL", struct.pack(">II", count, 0))
        sequence = 0
        for index, image in enumerate(frames):
            chunk(stream, b"fcTL", struct.pack(">IIIIIHHBB", sequence, width, height, 0, 0, 1, fps, 0, 0))
            sequence += 1
            pixels = image.tobytes()
            compressor = zlib.compressobj()
            compressed = []
            for offset in range(0, len(pixels), width):
                compressed.append(compressor.compress(b"\x00" + pixels[offset:offset + width]))
            compressed.append(compressor.flush())
            data = b"".join(compressed)
            if index == 0:
                chunk(stream, b"IDAT", data)
            else:
                chunk(stream, b"fdAT", struct.pack(">I", sequence) + data)
                sequence += 1
        chunk(stream, b"IEND", b"")

def gif(path, frames, fps):
    with path.open("wb") as stream:
        for index, image in enumerate(frames):
            if index == 0:
                header, _ = GifImagePlugin.getheader(image, info={"loop": 0, "background": 0, "optimize": False})
                stream.writelines(header)
            duration = (round((index + 1) * 100 / fps) - round(index * 100 / fps)) * 10
            stream.writelines(GifImagePlugin.getdata(image, duration=duration, disposal=2, transparency=0))
        stream.write(b";")

def video(path, frames, width, height, fps, kind, matte):
    import av

    mp4 = kind == "mp4"
    out_w = width + width % 2 if mp4 else width
    out_h = height + height % 2 if mp4 else height
    kwargs = {"options": {"movflags": "+faststart"}} if mp4 else {}
    with av.open(str(path), mode="w", format=kind, **kwargs) as container:
        track = container.add_stream("libx264" if mp4 else "libvpx-vp9", rate=fps)
        track.width, track.height = out_w, out_h
        track.pix_fmt = "yuv420p" if mp4 else "yuv444p"
        track.options = {"crf": "12", "preset": "fast"} if mp4 else {"lossless": "1", "deadline": "good", "cpu-used": "4"}
        for image in frames:
            rgba = image.convert("RGBA")
            canvas = Image.new("RGB", (out_w, out_h), matte)
            canvas.paste(rgba.convert("RGB"), (0, 0), rgba.getchannel("A"))
            frame = av.VideoFrame.from_image(canvas)
            for packet in track.encode(frame):
                container.mux(packet)
        for packet in track.encode():
            container.mux(packet)

def export(scene, target, kind, scale=1, frame=0, progress=lambda done, total: None):
    if kind not in FORMATS:
        raise ValueError(tr('書き出し形式が無効です'))
    scale = number(scale, 1, 8, "scale")
    frame = number(frame, 0, scene.frames - 1, "frame")
    width, height = scene.width * scale, scene.height * scale
    target = Path(target)
    fd, scratch = tempfile.mkstemp(prefix=".dotpikouf-export-", suffix="." + kind, dir=target.parent)
    os.close(fd)
    scratch = Path(scratch)

    def images():
        for index in range(scene.frames):
            yield render(scene, index).resize((width, height), Image.Resampling.NEAREST)
            progress(index + 1, scene.frames)

    try:
        if kind == "png":
            render(scene, frame).resize((width, height), Image.Resampling.NEAREST).save(scratch, format="PNG")
            progress(1, 1)
        elif kind == "gif":
            gif(scratch, images(), scene.fps)
        elif kind == "apng":
            apng(scratch, images(), width, height, scene.fps, scene.frames, scene.palette)
        else:
            video(scratch, images(), width, height, scene.fps, kind, rgb(scene.palette[0]))
        os.replace(scratch, target)
    finally:
        scratch.unlink(missing_ok=True)
