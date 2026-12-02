# Third-Party Components

DotPikouf.exe bundles Python, Tcl/Tk and Pillow. Dependency versions are pinned in `requirements.txt` and `requirements-build.txt`.

- [CPython 3.10.6 source and license](https://github.com/python/cpython/tree/v3.10.6), with the installed notice in `licenses/Python.txt`.
- The Windows Python build uses the Microsoft Visual C++ runtime. Its distributable-code notice is included in `licenses/Python.txt`. See [Microsoft's redistribution terms](https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files).
- [Tcl/Tk license](https://www.tcl-lang.org/software/tcltk/license.html) and [Tk source](https://github.com/tcltk/tk).
- [Pillow 12.3.0](https://pypi.org/project/pillow/12.3.0/), with its license in `licenses/Pillow.txt`.
- [PyInstaller and its bootloader exception](https://pyinstaller.org/en/stable/license.html).

WebM and MP4 use a separately installed FFmpeg executable. This distribution excludes FFmpeg, PyAV and their codec binaries. Use the license notices and source availability information supplied by your FFmpeg provider. Review the provider's conditions if you redistribute FFmpeg with DotPikouf. [FFmpeg licensing information](https://ffmpeg.org/legal.html)
