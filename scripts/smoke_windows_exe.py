"""Smoke-test the actual Windows executable on a clean profile and system-only PATH."""

import base64
import ctypes
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from PIL import Image
from PyInstaller.archive.readers import CArchiveReader

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dotpikouf.model import blank, save_scene


def call(exe, args, env, data=None):
    result = subprocess.run([str(exe), *args], input=data, capture_output=True,
                            env=env, timeout=45, check=True)
    return list(map(json.loads,result.stdout.splitlines()))


def smoke_exports(exe, project, env):
    for kind, expected in (("png", "PNG"), ("gif", "GIF"), ("apng", "PNG")):
        output = project.with_suffix(f".{kind}")
        report, = call(exe, ["--export", str(project), str(output)], env)
        assert report["format"] == kind
        with Image.open(output) as image:
            assert image.format == expected
            image.verify()

    ffmpeg = os.environ.get("DOTPIKOUF_FFMPEG")
    if ffmpeg:
        env = dict(env, DOTPIKOUF_FFMPEG=ffmpeg)
        for kind, signature in (("mp4", b"ftyp"), ("webm", b"\x1a\x45\xdf\xa3")):
            output = project.with_suffix(f".{kind}")
            report, = call(exe, ["--export", str(project), str(output)], env)
            assert report["format"] == kind
            with output.open("rb") as stream:
                assert signature in stream.read(12)
        print("Packaged MP4 and WebM export passed using an external FFmpeg.")


def smoke(exe):
    contents = CArchiveReader(str(exe)).toc
    names = [name.lower().replace("\\","/") for name in contents]
    disallowed = ("av.libs/", "avcodec", "avformat", "ffmpeg.exe", "libx264", "libx265")
    if any(any(marker in name for marker in disallowed) for name in names):
        raise RuntimeError("The executable bundles an external video encoder.")

    with tempfile.TemporaryDirectory(prefix="dotpikouf-smoke-") as profile:
        name = Path(profile).name
        project = Path(profile)/"smoke.dotpikouf"
        save_scene(project,blank(name,width=16,height=16))
        env = {name: value for name,value in os.environ.items()
               if not name.upper().startswith("PYTHON") and name.upper()!="DOTPIKOUF_FFMPEG"}
        system = Path(env.get("SYSTEMROOT",r"C:\Windows"))
        env["PATH"] = os.pathsep.join((str(system/"System32"),str(system)))
        env["DOTPIKOUF_DATA_DIR"] = profile
        start = subprocess.STARTUPINFO()
        start.dwFlags = subprocess.STARTF_USESHOWWINDOW
        start.wShowWindow = 0
        editor = subprocess.Popen([str(exe),str(project)],env=env,startupinfo=start)
        try:
            requests = [
                {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"release-smoke","version":"1"}}},
                {"jsonrpc":"2.0","method":"notifications/initialized"},
                {"jsonrpc":"2.0","id":2,"method":"tools/list"},
                {"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"scene_context","arguments":{}}},
                {"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"image_view","arguments":{"target":"canvas"}}},
            ]
            data = ("\n".join(map(json.dumps,requests))+"\n").encode()
            last = {}
            for _ in range(3):
                last = {item["id"]: item["result"] for item in call(exe,["--mcp"],env,data)}
                if not last[3].get("isError"):
                    break
                time.sleep(.5)
            if last[3].get("isError"):
                raise RuntimeError(last[3]["content"])
            assert last[1]["serverInfo"]["name"] == "dotpikouf"
            assert {"scene_context", "image_view"} <= {item["name"] for item in last[2]["tools"]}
            assert last[3]["structuredContent"]["name"]==name
            canvas = next(item for item in last[4]["content"] if item["type"]=="image")
            assert canvas["mimeType"]=="image/png"
            with Image.open(io.BytesIO(base64.b64decode(canvas["data"],validate=True))) as image:
                assert image.format=="PNG"
                image.verify()
            smoke_exports(exe, project, env)
        finally:
            # The one-file bootloader is a parent process. Close the GUI child so the
            # bootloader can finish cleaning up its extraction directory.
            user32 = ctypes.WinDLL("user32")
            user32.FindWindowW.argtypes = [ctypes.c_wchar_p,ctypes.c_wchar_p]
            user32.FindWindowW.restype = ctypes.c_void_p
            user32.PostMessageW.argtypes = [ctypes.c_void_p,ctypes.c_uint,ctypes.c_size_t,ctypes.c_ssize_t]
            window = user32.FindWindowW(None,f"DotPikouf  |  {name}")
            if window:
                user32.PostMessageW(window,0x0010,0,0)
            try:
                editor.wait(timeout=4 if window else .1)
            except subprocess.TimeoutExpired:
                editor.terminate()
                editor.wait(timeout=10)


if __name__ == "__main__":
    if len(sys.argv)!=2:
        raise SystemExit("Usage: python scripts/smoke_windows_exe.py path/to/DotPikouf.exe")
    smoke(Path(sys.argv[1]).resolve())
    print("Packaged Windows GUI, MCP, PNG, GIF and APNG passed with a clean profile. No FFmpeg bundled.")
