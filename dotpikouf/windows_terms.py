"""Local consent for Microsoft code in the packaged Windows runtime."""

import ctypes
import hashlib
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from .settings import data_home


FILENAME = "Microsoft-Distributable-Code.txt"
TITLE = "DotPikouf - Microsoft Distributable Code"


def packaged_windows():
    return sys.platform == "win32" and getattr(sys, "frozen", False)


def accept(allow_prompt, redistribution=False):
    terms = (Path(sys._MEIPASS) / "licenses" / FILENAME).read_bytes()
    fingerprint = hashlib.sha256(terms).hexdigest()
    role = "redistributor" if redistribution else "end-user"
    directory = data_home()
    receipt = directory / f"microsoft-code-{role}.accepted"
    try:
        if receipt.read_bytes() == fingerprint.encode("ascii"):
            return True
    except FileNotFoundError:
        pass
    if not allow_prompt:
        return False

    purpose = "redistribution" if redistribution else "use"
    prompt = terms.decode("utf-8") + f"\nDo you agree to these terms for {purpose}?\n"
    if ctypes.windll.user32.MessageBoxW(None, prompt, TITLE, 0x124) != 6:
        return False

    directory.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=directory, delete=False) as temp:
        pending = Path(temp.name)
        try:
            temp.write(fingerprint.encode("ascii"))
            temp.close()
            pending.replace(receipt)
        finally:
            pending.unlink(missing_ok=True)
    return True


def require(argv):
    if not packaged_windows():
        return
    redistribution = argv == ["--redistribution-terms"]
    headless = bool(argv and argv[0] in ("--mcp", "--mcp-spec", "--export"))
    try:
        if accept(not headless, redistribution):
            if redistribution:
                raise SystemExit(0)
            return
        message = "Microsoft code terms must be accepted in the DotPikouf GUI before use."
    except OSError as error:
        message = f"Could not load or save Microsoft code acceptance: {error}"

    if headless:
        from .mcp import std_stream

        try:
            stream = std_stream(sys.stderr, -12, "wb")
            stream.write((message + "\n").encode("utf-8"))
            stream.flush()
        except OSError:
            pass
    elif message.startswith("Could not"):
        ctypes.windll.user32.MessageBoxW(None, message, TITLE, 0x10)
    raise SystemExit(1)
