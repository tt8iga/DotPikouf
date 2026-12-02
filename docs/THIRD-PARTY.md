# Third-Party Components

The Windows x64 ZIP includes the following notices alongside the executable.

- [CPython 3.14.10](https://www.python.org/downloads/release/python-31410/) in `licenses/Python.txt`. This includes the Windows binary notice and the notices supplied by the Python installer for components such as bzip2, libffi and Zstandard.
- [Expat 2.9.0 as shipped by CPython](https://github.com/python/cpython/blob/v3.14.10/Modules/expat/COPYING) in `licenses/Expat-2.9.0.txt`.
- [Tcl 9.0.4](https://github.com/tcltk/tcl/blob/core-9-0-4/license.terms) and [Tk 9.0.4](https://github.com/tcltk/tk/blob/core-9-0-4/license.terms) in their respective files in `licenses/`.
- [LibTomMath](https://github.com/tcltk/tcl/blob/core-9-0-4/libtommath/LICENSE) from the Tcl build, [zlib 1.3.2](https://github.com/madler/zlib/blob/v1.3.2/LICENSE), and the notices for [mpdecimal, liblzma and zlib-ng from CPython's Windows build](https://github.com/python/cpython/blob/v3.14.10/PCbuild/get_externals.bat) in `licenses/`.
- [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/) and its wheel's native image libraries in `licenses/Pillow.txt`. This wheel includes the [OpenJPEG security fix](https://github.com/python-pillow/Pillow/security/advisories/GHSA-78g4-xqwv-q3g8).
- [PyInstaller 6.22.3 and its bootloader exception](https://pyinstaller.org/en/stable/license.html).

## Microsoft code in the Windows binaries

The [CPython Windows binary notice](https://github.com/python/cpython/blob/v3.14.10/PC/crtlicense.txt) applies to Microsoft code linked into the bundled CPython binaries. The ZIP includes `licenses/Microsoft-Distributable-Code.txt`. The executable displays the same text on the first launch for each local DotPikouf profile. A refusal leaves the profile unapproved. Command-line export and MCP require prior consent and never display a dialog. Changed terms require fresh consent.

Before sharing the binary ZIP, run `DotPikouf.exe --redistribution-terms` and review the terms for redistribution. Each distributor must verify its authorization under the applicable [Microsoft license](https://visualstudio.microsoft.com/license-terms/), keep both notices with the distribution and require its distributors and end users to affirmatively agree to sufficiently protective conditions. A local consent record does not grant redistribution rights or replace a distributor's own obligations. These conditions concern the embedded Microsoft code. The [DotPikouf MIT license](../LICENSE) continues to apply to DotPikouf source.

Install the [Microsoft Visual C++ v14 x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) directly from Microsoft if required. Windows supplies the Universal CRT. [Microsoft redistribution guidance](https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files)

The editor, STDIO MCP bridge and bundled plug-in host require no TLS. The executable omits CPython's optional OpenSSL modules and native OpenSSL libraries. When developing from source, keep the Python installation and its bundled libraries updated separately.

WebM and MP4 use a separately installed FFmpeg executable. This distribution excludes FFmpeg, PyAV and their codec binaries. Use the license notices and source availability information supplied by your FFmpeg provider. Review the provider's conditions if you redistribute FFmpeg with DotPikouf. [FFmpeg licensing information](https://ffmpeg.org/legal.html)
