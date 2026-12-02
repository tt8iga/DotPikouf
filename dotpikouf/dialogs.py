"""Small editor dialogs with validation while the dialog remains open."""

from .i18n import tr

import tkinter as tk

from .commands import line
from . import theme as t
from .theme import MONO, UI, box, button, check, entry, label

class Modal:
    def __init__(self, app, title, subtitle=""):
        self.app = app
        app.pause()
        window = self.window = tk.Toplevel(app.root, bg=t.PANEL)
        window.title(title)
        window.transient(app.root)
        window.resizable(False, False)
        self.body = box(window)
        self.body.pack(fill="both", expand=True, padx=19, pady=15)
        label(self.body, title, size=14, bold=True).pack(fill="x", pady=(0, 5))
        if subtitle:
            label(self.body, subtitle, fg=t.MUTED, size=9).pack(fill="x", pady=(0, 10))
        self.content = box(self.body)
        self.content.pack(fill="both", expand=True)
        self.error = label(self.body, "", fg=t.DANGER, size=9, wraplength=440, justify="left")
        self.error.pack(fill="x", pady=(4, 5))
        self.actions = box(self.body)
        self.actions.pack(fill="x")
        button(self.actions, tr('キャンセル'), window.destroy, compact=True).pack(side="right", padx=(6, 0))
        window.bind("<Escape>", lambda _: window.destroy())

    def accept(self, text, action):
        def apply():
            try:
                action()
            except (ValueError, OSError) as error:
                self.error.configure(text=str(error))
                return
            self.window.destroy()
        button(self.actions, text, apply, "main", compact=True).pack(side="right")
        self.window.bind("<Return>", lambda _: apply())

    def wait(self, focus=None):
        self.window.update_idletasks()
        root = self.app.root
        child = self.window
        x = max(0, root.winfo_rootx() + (root.winfo_width() - child.winfo_reqwidth()) // 2)
        y = max(0, root.winfo_rooty() + (root.winfo_height() - child.winfo_reqheight()) // 2)
        child.geometry(f"+{x}+{y}")
        self.app.modal_depth += 1
        try:
            child.grab_set()
            (focus or child).focus_set()
            root.wait_window(child)
        finally:
            self.app.modal_depth -= 1

def form(app, title, subtitle, fields, apply, action=None, choices=None):
    modal = Modal(app, title, subtitle)
    grid = modal.content
    variables = {}
    first = None
    for row, (key, caption, initial) in enumerate(fields):
        label(grid, caption, fg=t.MUTED, size=9).grid(row=row, column=0, sticky="w", padx=(0, 22), pady=3)
        if type(initial) is bool:
            var = tk.BooleanVar(value=initial)
            widget = check(grid, tr('有効'), var)
        elif choices and key in choices:
            options = choices[key]
            var = tk.StringVar(value=initial)
            widget = tk.OptionMenu(grid, var, *options)
            widget.configure(bg=t.RAISED, fg=t.INK, activebackground=t.SELECTED, activeforeground=t.INK, bd=0,
                             highlightthickness=1, highlightbackground=t.BORDER, highlightcolor=t.ACCENT, anchor="w")
            widget["menu"].configure(bg=t.RAISED, fg=t.INK, activebackground=t.SELECTED, activeforeground=t.INK)
        else:
            var = tk.StringVar(value=str(initial))
            widget = entry(grid, var, width=23 if isinstance(initial, str) else 12)
            if first is None:
                first = widget
        widget.grid(row=row, column=1, sticky="ew", pady=3)
        variables[key] = (var, initial, caption)

    def parse():
        values = {}
        for key, (var, initial, caption) in variables.items():
            value = var.get()
            if type(initial) is int:
                try:
                    value = int(value, 10)
                except ValueError as error:
                    raise ValueError(tr('{0}には整数を入力してください', caption)) from error
            values[key] = value
        apply(values)

    modal.accept(action or tr('適用'), parse)
    modal.wait(first)

def tile_editor(app, tile=None):
    scene = app.scene
    modal = Modal(app, tr('タイルを編集') if tile else tr('新規タイル'), tr('左ボタンで描画、右ボタンで消去します。'))
    size = scene.tile_size
    pixels = bytearray(tile.pixels) if tile else bytearray(size ** 2)
    name = tk.StringVar(value=tile.name if tile else tr('タイル {0}', len(scene.tiles) + 1))
    entry(modal.content, name, width=26).pack(fill="x", pady=(0, 9))
    scale = max(8, 264 // size)
    canvas = tk.Canvas(modal.content, width=size*scale, height=size*scale, bg=t.STAGE, bd=0, highlightthickness=0, cursor="crosshair")
    canvas.pack()
    picker = tk.Canvas(modal.content, width=265, height=20 * ((len(scene.palette) + 13) // 13), bg=t.PANEL, bd=0, highlightthickness=0,
                       cursor="hand2")
    picker.pack(pady=(8, 0))
    selected = app.color
    last = None

    def draw_pixels():
        canvas.delete("all")
        for i, v in enumerate(pixels):
            x, y = (i % size)*scale, (i // size)*scale
            color = scene.palette[v - 1] if v else "#273141" if (i % size + i // size) % 2 else "#1e2735"
            canvas.create_rectangle(x, y, x+scale, y+scale, fill=color, outline=t.BORDER)

    def draw_picker():
        picker.delete("all")
        for i, shade in enumerate(["#657183", *scene.palette]):
            x, y = (i % 13)*20 + 2, (i // 13)*20 + 2
            picker.create_rectangle(x, y, x+16, y+16, fill=shade, outline=t.ACCENT if i == selected else t.BORDER)
            if not i:
                picker.create_line(x, y+16, x+16, y, fill=t.INK)

    def pick(e):
        nonlocal selected
        i = (e.x - 2) // 20 + (e.y - 2) // 20 * 13
        if 0 <= i <= len(scene.palette):
            selected = i
            draw_picker()

    def draw(e, erase, begin):
        nonlocal last
        x, y = e.x // scale, e.y // scale
        if 0 <= x < size and 0 <= y < size:
            for xx, yy in line(*(last if last and not begin else (x, y)), x, y):
                pixels[yy*size+xx] = 0 if erase else selected
            last = (x,y)
            draw_pixels()

    def save():
        result = app.apply([{"op":"tile.set","name":name.get(),"pixels":list(pixels),"tile":tile.id if tile else None}])
        app.tile = result["results"][0]
        app.tools.paint_tiles()

    def remove():
        try:
            app.apply([{"op":"tile.remove","tile":tile.id}])
        except ValueError as error:
            modal.error.configure(text=str(error))
            return
        modal.window.destroy()

    if tile:
        button(modal.actions, tr('削除'), remove, compact=True).pack(side="left")
    canvas.bind("<Button-1>", lambda e: draw(e, False, True))
    canvas.bind("<B1-Motion>", lambda e: draw(e, False, False))
    canvas.bind("<Button-3>", lambda e: draw(e, True, True))
    canvas.bind("<B3-Motion>", lambda e: draw(e, True, False))
    picker.bind("<Button-1>", pick)
    draw_pixels()
    draw_picker()
    modal.accept(tr('保存'), save)
    modal.wait()
