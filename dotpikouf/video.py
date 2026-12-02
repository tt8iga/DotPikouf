"""Encode a rendered frame stream using a separately installed FFmpeg executable."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

from PIL import Image

from .i18n import loc

VIDEO_FORMATS = ("webm", "mp4")
TIMEOUT_SECONDS = 600


def find_ffmpeg():
    """Resolve an executable from an explicit setting or absolute PATH entries."""
    configured = os.environ.get("DOTPIKOUF_FFMPEG")
    name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    if configured:
        candidates = [Path(configured)]
    else:
        candidates = [Path(directory.strip('"')) / name
                      for directory in os.environ.get("PATH", "").split(os.pathsep) if directory]
    for candidate in candidates:
        if (candidate.is_absolute() and (os.name != "nt" or candidate.suffix.lower() == ".exe")
                and candidate.is_file() and os.access(candidate, os.X_OK)):
            return candidate
    raise ValueError(loc(
        "WebM/MP4 export needs a separate FFmpeg installation. Set DOTPIKOUF_FFMPEG to its absolute executable path or add it to PATH.",
        "WebM・MP4の書き出しには別途FFmpegが必要です。DOTPIKOUF_FFMPEGに実行ファイルの絶対パスを設定するか、PATHに追加してください。"
    ))


def launch(command, errors):
    kwargs = {"stdin":subprocess.PIPE,"stdout":subprocess.DEVNULL,"stderr":errors}
    if os.name != "nt":
        return subprocess.Popen(command,**kwargs)
    kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    if not getattr(sys, "frozen", False):
        return subprocess.Popen(command,**kwargs)
    # PyInstaller adds its extraction directory to Windows DLL lookup. The
    # external executable needs its own DLLs, then the editor restores its path.
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.SetDllDirectoryW.argtypes = [ctypes.c_wchar_p]
    if not kernel.SetDllDirectoryW(None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return subprocess.Popen(command,**kwargs)
    finally:
        kernel.SetDllDirectoryW(sys._MEIPASS)


def encode_video(path, frames, width, height, fps, kind, matte):
    ffmpeg = find_ffmpeg()
    mp4 = kind == "mp4"
    out_w, out_h = (width + width % 2, height + height % 2) if mp4 else (width, height)
    encoding = (["-c:v","libx264","-pix_fmt","yuv420p","-crf","12","-preset","fast","-movflags","+faststart"]
                if mp4 else ["-c:v","libvpx-vp9","-pix_fmt","yuv444p","-lossless","1","-deadline","good","-cpu-used","4"])
    command = [str(ffmpeg),"-hide_banner","-loglevel","error","-nostdin","-y",
               "-f","rawvideo","-pixel_format","rgb24","-video_size",f"{out_w}x{out_h}",
               "-framerate",str(fps),"-i","pipe:0","-an","-filter_threads","1",
               *encoding,"-threads","4","-f",kind,str(path.resolve())]
    expired = threading.Event()
    with tempfile.TemporaryFile() as errors, launch(command, errors) as worker:
        def timeout():
            if worker.poll() is None:
                expired.set()
                worker.kill()
        deadline = threading.Timer(TIMEOUT_SECONDS,timeout)
        deadline.start()
        pipe_closed_early = False
        try:
            try:
                with worker.stdin as stream:
                    for image in frames:
                        rgba = image.convert("RGBA")
                        canvas = Image.new("RGB", (out_w, out_h), matte)
                        canvas.paste(rgba.convert("RGB"), (0, 0), rgba.getchannel("A"))
                        stream.write(canvas.tobytes())
            except BrokenPipeError:
                pipe_closed_early = True
            code = worker.wait()
        except BaseException:
            worker.kill()
            raise
        finally:
            deadline.cancel()
        if expired.is_set():
            raise ValueError(loc("FFmpeg export timed out.", "FFmpegの書き出しがタイムアウトしました。"))
        if code or pipe_closed_early or not path.stat().st_size:
            errors.seek(0)
            diagnostic = errors.read(4096).decode("utf-8",errors="replace").strip()
            hint = loc("FFmpeg export failed. Check for the libx264 and libvpx-vp9 encoders.",
                       "FFmpegで書き出せませんでした。libx264とlibvpx-vp9を利用できるか確認してください。")
            raise ValueError(f"{hint}\n{diagnostic}" if diagnostic else hint)
