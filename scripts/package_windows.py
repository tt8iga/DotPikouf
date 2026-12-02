"""Build a distribution ZIP from the freshly built Windows executable."""

import argparse
import hashlib
from importlib.metadata import distribution
from pathlib import Path, PureWindowsPath
import pyexpat
import sys
import sysconfig
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from PyInstaller.archive.readers import CArchiveReader


ROOT = Path(__file__).resolve().parents[1]
EXE = "DotPikouf.exe"
ZIP = "DotPikouf-1.0-windows-x64.zip"
PYTHON = (3, 14, 10)
EXPAT = "2.9.0"


def check_runtime():
    if sysconfig.get_platform() != "win-amd64" or sys.version_info[:3] != PYTHON:
        raise ValueError("Use the official Windows x64 CPython 3.14.10 build.")
    if pyexpat.EXPAT_VERSION != f"expat_{EXPAT}":
        raise ValueError("The bundled Expat version differs from the audited license.")


def check_executable(executable):
    archive = CArchiveReader(str(executable))
    for entry in archive.toc:
        name = PureWindowsPath(entry).name.lower()
        if name.startswith((
            "vcruntime", "msvcp", "concrt", "api-ms-win-", "ext-ms-win-",
            "avcodec", "avformat", "avutil", "avdevice", "avfilter",
            "swscale", "swresample", "libx264", "libx265", "ffmpeg",
            "libcrypto", "libssl", "_ssl.", "_hashlib.",
        )) or name == "ucrtbase.dll" or "av.libs" in PureWindowsPath(entry.lower()).parts:
            raise ValueError(f"Unexpected dependency in the executable: {entry}")
    for name in ("pyexpat.pyd", "tcl90.dll", "tcl9tk90.dll", "libtommath.dll", "zlib1.dll"):
        source = Path(sys.base_prefix, "DLLs", name)
        if archive.extract(name) != source.read_bytes():
            raise ValueError(f"The executable contains an unexpected binary: {name}")


def package(destination):
    executable = destination / EXE
    check_executable(executable)
    terms = ROOT / "licenses" / "Microsoft-Distributable-Code.txt"
    archive = CArchiveReader(str(executable))
    if archive.extract(r"licenses\Microsoft-Distributable-Code.txt") != terms.read_bytes():
        raise ValueError("The embedded and published Microsoft code terms differ.")
    pillow = distribution("Pillow")
    pillow_license = next(
        pillow.locate_file(path) for path in pillow.files
        if path.name == "LICENSE" and path.parent.name == "licenses"
    )
    expat_license = ROOT / "licenses" / f"Expat-{EXPAT}.txt"
    if hashlib.sha256(expat_license.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != (
        "31b15de82aa19a845156169a17a5488bf597e561b2c318d159ed583139b25e87"
    ):
        raise ValueError("Expat license must match the audited CPython source.")

    files = {
        EXE: executable,
        "LICENSE": ROOT / "LICENSE",
        "THIRD-PARTY.md": ROOT / "docs" / "THIRD-PARTY.md",
        "licenses/Python.txt": Path(sys.base_prefix) / "LICENSE.txt",
        "licenses/Pillow.txt": pillow_license,
        "licenses/Microsoft-Distributable-Code.txt": terms,
        f"licenses/Expat-{EXPAT}.txt": expat_license,
        "licenses/LibTomMath.txt": ROOT / "licenses" / "LibTomMath.txt",
        "licenses/mpdecimal-4.0.0.txt": ROOT / "licenses" / "mpdecimal-4.0.0.txt",
        "licenses/Tcl-9.0.4.txt": ROOT / "licenses" / "Tcl-9.0.4.txt",
        "licenses/Tk-9.0.4.txt": ROOT / "licenses" / "Tk-9.0.4.txt",
        "licenses/XZ-5.2.5.txt": ROOT / "licenses" / "XZ-5.2.5.txt",
        "licenses/zlib-1.3.2.txt": ROOT / "licenses" / "zlib-1.3.2.txt",
        "licenses/zlib-ng-2.2.4.txt": ROOT / "licenses" / "zlib-ng-2.2.4.txt",
    }
    with tempfile.TemporaryDirectory(dir=destination) as staging:
        candidate = Path(staging) / ZIP
        with ZipFile(candidate, "w", compression=ZIP_DEFLATED) as bundle:
            for name, source in files.items():
                bundle.write(source, name)
        with ZipFile(candidate) as bundle:
            if bundle.testzip() is not None:
                raise ValueError("The Windows distribution ZIP failed its integrity check.")
        candidate.replace(destination / ZIP)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", nargs="?", type=Path)
    parser.add_argument("--check-runtime", action="store_true")
    args = parser.parse_args()
    check_runtime()
    if not args.check_runtime:
        if args.destination is None:
            parser.error("a destination folder is required")
        package(args.destination)
