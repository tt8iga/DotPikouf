"""Copy/paste indexed patches and interoperable Windows clipboard PNG/DIBV5."""

from .i18n import tr

from dataclasses import dataclass
from ctypes import WinDLL, get_last_error, memmove, sizeof, Structure, WinError, c_long, c_uint, c_void_p
from ctypes import wintypes
from io import BytesIO

from PIL import Image, ImageGrab

from .convert import quantized_rgba
from .render import put_indexed

class BitmapV5Header(Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("width", c_long), ("height", c_long),
        ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("compression", wintypes.DWORD),
        ("image_size", wintypes.DWORD), ("x_resolution", c_long), ("y_resolution", c_long),
        ("colors", wintypes.DWORD), ("important", wintypes.DWORD),
        ("red", wintypes.DWORD), ("green", wintypes.DWORD), ("blue", wintypes.DWORD), ("alpha", wintypes.DWORD),
        ("color_space", wintypes.DWORD), ("endpoints", c_long * 9),
        ("gamma_r", wintypes.DWORD), ("gamma_g", wintypes.DWORD), ("gamma_b", wintypes.DWORD),
        ("intent", wintypes.DWORD), ("profile_data", wintypes.DWORD), ("profile_size", wintypes.DWORD),
        ("reserved", wintypes.DWORD),
    ]

def function(library, name, args, returns):
    proc = getattr(library, name)
    proc.argtypes, proc.restype = args, returns
    return proc

def write_windows(owner, image):
    user, kernel = WinDLL("user32", use_last_error=True), WinDLL("kernel32", use_last_error=True)
    h, b = wintypes.HANDLE, wintypes.BOOL
    open_clip = function(user, "OpenClipboard", [wintypes.HWND], b)
    empty = function(user, "EmptyClipboard", [], b)
    close = function(user, "CloseClipboard", [], b)
    register = function(user, "RegisterClipboardFormatW", [wintypes.LPCWSTR], c_uint)
    put = function(user, "SetClipboardData", [c_uint, h], h)
    alloc = function(kernel, "GlobalAlloc", [c_uint, c_void_p], h)
    lock = function(kernel, "GlobalLock", [h], c_void_p)
    unlock = function(kernel, "GlobalUnlock", [h], b)
    free = function(kernel, "GlobalFree", [h], h)
    ancestor = function(user, "GetAncestor", [wintypes.HWND, c_uint], wintypes.HWND)

    stream = BytesIO()
    image.save(stream, format="PNG")
    bgra = image.tobytes("raw", "BGRA")
    header = BitmapV5Header()
    header.size, header.width, header.height = sizeof(header), image.width, -image.height
    header.planes, header.bits, header.compression, header.image_size = 1, 32, 3, len(bgra)
    header.red, header.green, header.blue, header.alpha = 0xff0000, 0xff00, 0xff, 0xff000000
    header.color_space, header.intent = 0x73524742, 4
    if not open_clip(ancestor(owner, 2) or owner):
        raise WinError(get_last_error())
    try:
        if not empty():
            raise WinError(get_last_error())
        written = False
        rejected = 0
        for fmt, data in ((register("PNG"), stream.getvalue()), (17, bytes(header)+bgra)):
            if not fmt:
                continue
            memory = alloc(2, len(data))
            if not memory:
                raise WinError(get_last_error())
            pointer = lock(memory)
            if not pointer:
                free(memory)
                raise WinError(get_last_error())
            memmove(pointer, data, len(data))
            unlock(memory)
            if put(fmt, memory):
                written = True
            else:
                rejected = get_last_error()
                free(memory)
        if not written:
            raise WinError(rejected)
    finally:
        close()

def clipboard_sequence():
    user = WinDLL("user32", use_last_error=True)
    return function(user, "GetClipboardSequenceNumber", [], wintypes.DWORD)()

@dataclass
class ClipboardPatch:
    image: Image.Image
    colors: tuple
    indices: bytes
    origin: tuple

class ImageClipboard:
    def __init__(self):
        self.patch = None
        self.fallback_sequence = None

    def copy(self, image, scene, origin, owner):
        rgba = put_indexed(image, scene).convert("RGBA")
        self.patch = ClipboardPatch(rgba, tuple(scene.palette), image.tobytes(), origin)
        try:
            write_windows(owner, rgba)
        except OSError:
            self.fallback_sequence = clipboard_sequence()
            return False
        self.fallback_sequence = None
        return True

    def read(self, scene):
        patch = self.patch
        if patch and self.fallback_sequence is not None and self.fallback_sequence == clipboard_sequence():
            image = patch.image
        else:
            try:
                image = ImageGrab.grabclipboard()
            except OSError:
                image = patch.image if patch else None
        if not isinstance(image, Image.Image):
            raise ValueError(tr('画像をクリップボードにコピーしてください'))
        if image.width * image.height > 32 * 1024 * 1024:
            raise ValueError(tr('クリップボードの画像が大きすぎます'))
        if patch and image.size == patch.image.size and image.convert("RGBA").tobytes() == patch.image.tobytes():
            if tuple(scene.palette) == patch.colors:
                return Image.frombytes("L", image.size, patch.indices), patch.origin
            return quantized_rgba(image, scene), patch.origin
        clipped = image.crop((0, 0, min(image.width, scene.width), min(image.height, scene.height)))
        return quantized_rgba(clipped, scene), (0, 0)
