"""GUI and MCP entry points for both source and packaged builds."""

from .i18n import tr

import sys


def export_cli(argv):
    import argparse
    import json
    from pathlib import Path

    from .export import FORMATS, export
    from .mcp import std_stream
    from .model import read_scene

    def report(record, error=False):
        try:
            sink = std_stream(sys.stderr if error else sys.stdout, -12 if error else -11, "wb")
            sink.write((json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8"))
            sink.flush()
        except OSError:
            pass  # Running without redirected stdio still returns an exit status.

    parser = argparse.ArgumentParser(prog="DotPikouf.exe --export", add_help=False, exit_on_error=False)
    parser.add_argument("project", nargs="?")
    parser.add_argument("output", nargs="?")
    parser.add_argument("--format", choices=FORMATS)
    parser.add_argument("--scale", type=int, default=1)
    parser.add_argument("--frame", type=int, default=0)
    parser.add_argument("--help", action="store_true")
    try:
        args, extra = parser.parse_known_args(argv)
        if args.help:
            report({"usage": parser.format_usage().strip()})
            return 0
        if extra or not args.project or not args.output:
            raise ValueError(parser.format_usage().strip())
        project, target = Path(args.project), Path(args.output)
        if project.resolve() == target.resolve():
            raise ValueError(tr('書き出し先は作品ファイルと別のパスを指定してください'))
        kind = args.format or target.suffix.removeprefix(".").lower()
        export(read_scene(project), target, kind, args.scale, args.frame)
        report({"output": str(target.resolve()), "format": kind})
    except Exception as error:
        report({"error": str(error)}, error=True)
        return 1
    return 0


def main():
    from .windows_terms import require

    require(sys.argv[1:])
    if sys.argv[1:] == ["--mcp-spec"]:
        from .mcp import encode, public_contract, std_stream
        stream = std_stream(sys.stdout,-11,"wb")
        stream.write(encode(public_contract())+b"\n")
        stream.flush()
        return
    if sys.argv[1:] == ["--mcp"]:
        from .mcp import serve_stdio
        serve_stdio()
        return
    if sys.argv[1:2] == ["--export"]:
        raise SystemExit(export_cli(sys.argv[2:]))

    import tkinter as tk
    from tkinter import messagebox
    from .ui import Editor

    root = tk.Tk()
    try:
        Editor(root, sys.argv[1] if len(sys.argv) > 1 else None)
    except (OSError, ValueError) as error:
        root.withdraw()
        messagebox.showerror("DotPikouf", str(error), parent=root)
        root.destroy()
        return
    root.mainloop()
