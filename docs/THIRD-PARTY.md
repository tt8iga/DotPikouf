# Third-Party Components

DotPikouf.exe bundles Python, Tcl/Tk, Pillow, PyAV, and the libraries provided by the selected PyAV Windows x64 wheel. Dependency versions are pinned in `requirements.txt` and `requirements-build.txt`.

- [CPython 3.10.6 source and license](https://github.com/python/cpython/tree/v3.10.6), with the installed notice in `licenses/Python.txt`.
- [Tcl/Tk license](https://www.tcl-lang.org/software/tcltk/license.html) and [Tk source](https://github.com/tcltk/tk).
- [Pillow 12.3.0](https://pypi.org/project/pillow/12.3.0/), with its license in `licenses/Pillow.txt`.
- [PyAV 13.1.0 wheel](https://pypi.org/project/av/13.1.0/) and [source](https://github.com/PyAV-Org/PyAV/tree/v13.1.0), with its license in `licenses/PyAV.txt`.
- [FFmpeg 7.0 source](https://ffmpeg.org/releases/ffmpeg-7.0.tar.xz) and [licensing information](https://ffmpeg.org/legal.html). The wheel includes GPL codecs such as [x264](https://code.videolan.org/videolan/x264) and [x265](https://bitbucket.org/multicoreware/x265_git/src/master/), and [libvpx](https://chromium.googlesource.com/webm/libvpx/).
- [PyInstaller and its bootloader exception](https://pyinstaller.org/en/stable/license.html).
