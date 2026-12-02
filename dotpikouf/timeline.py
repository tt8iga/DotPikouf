"""Scrollable multi-track sequencer for cels and transform keys."""

from .i18n import loc, tr

import tkinter as tk

from . import theme as t
from .theme import MONO, UI, Scrollbar, box, button, label

ROW = 19
RULER = 23
TRACK = 162

class Timeline:
    def __init__(self, parent, app):
        self.app = app
        self.container = box(parent)
        toolbar = box(self.container)
        toolbar.pack(fill="x", padx=12, pady=(6, 5))
        app.dock_grip(toolbar, "timeline", side="left")
        label(toolbar, tr('タイムライン'), size=11, bold=True).pack(side="left", padx=(0, 10))
        self.play = button(toolbar, "▶", app.toggle_play, "active", compact=True, width=3)
        self.play.pack(side="left")
        self.play.bind("<Enter>", lambda _: app.say(loc("Play / pause","再生・停止") + "  " + app.preferences["shortcuts"]["play"]))
        button(toolbar, "│◀", lambda: app.seek(0), compact=True).pack(side="left", padx=(5, 0))
        button(toolbar, "‹", lambda: app.seek(app.frame - 1), compact=True, width=2).pack(side="left", padx=(4, 0))
        button(toolbar, "›", lambda: app.seek(app.frame + 1), compact=True, width=2).pack(side="left", padx=(4, 8))
        self.clock = label(toolbar, "", fg=t.ACCENT, mono=True, size=10)
        self.clock.pack(side="left", padx=4)
        label(toolbar, tr('● セル'), fg=t.TEAL, size=8).pack(side="right", padx=(9, 2))
        label(toolbar, tr('◆ 変形キー'), fg=t.LILAC, size=8).pack(side="right", padx=(7, 2))
        button(toolbar, tr('変形キー'), app.key_dialog, compact=True).pack(side="right", padx=(5, 0))
        button(toolbar, tr('セル編集'), app.cel_dialog, compact=True).pack(side="right", padx=(5, 0))

        body = box(self.container, t.STAGE)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 5))
        self.labels = tk.Canvas(body, height=RULER + ROW * 7, width=TRACK, bg=t.PANEL, bd=0, highlightthickness=0)
        self.labels.grid(row=0, column=0, sticky="ns")
        self.track = tk.Canvas(body, height=RULER + ROW * 7, bg=t.STAGE, bd=0, highlightthickness=0)
        self.track.grid(row=0, column=1, sticky="nsew")
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        hbar = Scrollbar(body, orient="horizontal", command=self.track.xview)
        hbar.grid(row=1, column=1, sticky="ew")
        vbar = Scrollbar(body, orient="vertical", command=self.yview)
        vbar.grid(row=0, column=2, sticky="ns")
        self.track.configure(xscrollcommand=hbar.set, yscrollcommand=vbar.set, yscrollincrement=ROW)
        self.labels.configure(yscrollincrement=ROW)
        self.track.bind("<Configure>", lambda _: self.draw())
        self.track.bind("<Button-1>", self.click)
        self.track.bind("<B1-Motion>", self.click)
        self.track.bind("<Double-Button-1>", self.double)
        self.labels.bind("<Button-1>", self.pick_label)
        for widget in (self.track, self.labels):
            widget.bind("<MouseWheel>", self.wheel)
            widget.bind("<Shift-MouseWheel>", self.scroll_horizontal)
        self.cell = 16

    def yview(self, *args):
        self.track.yview(*args)
        self.labels.yview(*args)

    def wheel(self, event):
        self.yview("scroll", -int(event.delta / 120), "units")
        return "break"

    def scroll_horizontal(self, event):
        self.track.xview_scroll(-int(event.delta / 120), "units")
        return "break"

    def row_layer(self, widget, y):
        layers = self.app.scene.layers
        i = int((widget.canvasy(y) - RULER) // ROW)
        return layers[len(layers) - 1 - i] if 0 <= i < len(layers) else None

    def click(self, event):
        layer = self.row_layer(self.track, event.y)
        if layer and layer.id != self.app.selected:
            self.app.select(layer.id)
        self.app.seek(int(self.track.canvasx(event.x) // self.cell))

    def double(self, event):
        self.click(event)
        layer = self.row_layer(self.track, event.y)
        if layer:
            self.app.key_dialog()

    def pick_label(self, event):
        layer = self.row_layer(self.labels, event.y)
        if layer:
            self.app.select(layer.id)

    def draw_playhead(self, ensure=False):
        app, cv = self.app, self.track
        self.clock.configure(text=f"{app.frame+1:03d} / {app.scene.frames:03d}   {app.frame/app.scene.fps:05.2f}s   {app.scene.fps:02d} fps")
        self.play.configure(text="Ⅱ" if app.playing else "▶")
        cv.delete("playhead")
        px = app.frame * self.cell + self.cell / 2
        height = max(cv.winfo_height(), RULER + ROW * len(app.scene.layers))
        cv.create_line(px, 0, px, height, fill=t.ACCENT, tags="playhead")
        cv.create_polygon(px-4, 0, px+4, 0, px+4, 5, px, 9, px-4, 5, fill=t.ACCENT, tags="playhead")
        if ensure:
            left = cv.canvasx(0)
            width = cv.winfo_width()
            if px < left or px > left + width - self.cell:
                cv.xview_moveto(max(0, px - self.cell) / max(width, self.cell * app.scene.frames))

    def draw(self):
        app, cv, names = self.app, self.track, self.labels
        cv.delete("all")
        names.delete("all")
        scene = app.scene
        self.cell = max(14, min(34, cv.winfo_width() // scene.frames))
        width = max(cv.winfo_width(), self.cell * scene.frames)
        height = max(cv.winfo_height(), RULER + ROW * len(scene.layers))
        cv.configure(scrollregion=(0, 0, width, height))
        names.configure(scrollregion=(0, 0, TRACK, height))
        cv.create_rectangle(0, 0, width, RULER, fill=t.PANEL, outline="")
        names.create_text(9, RULER / 2, anchor="w", text=tr('レイヤー'), fill=t.MUTED, font=(UI, 8, "bold"))
        for row, layer in enumerate(reversed(scene.layers)):
            y = RULER + row * ROW
            bg = t.SELECTED if layer.id == app.selected else (t.BASE if row % 2 == 0 else t.STAGE)
            for canvas, size in ((cv, width), (names, TRACK)):
                canvas.create_rectangle(0, y, size, y + ROW, fill=bg, outline="")
                canvas.create_line(0, y, size, y, fill=t.BORDER)
            names.create_text(10, y + ROW/2, anchor="w", text="▦" if layer.kind == "tile" else "▰",
                              fill=t.TEAL if layer.visible else t.MUTED, font=(UI, 9))
            short_name = layer.name[:15] + ("…" if len(layer.name) > 15 else "")
            names.create_text(29, y + ROW/2, anchor="w", text=short_name,
                              fill=t.INK if layer.id == app.selected else t.MUTED, font=(UI, 8))
        for f in range(scene.frames):
            x = f * self.cell
            major = f == 0 or (f + 1) % 6 == 0
            cv.create_line(x, RULER, x, height, fill=t.BORDER if major else t.PANEL)
            if major:
                cv.create_text(x + 4, 15, anchor="w", text=str(f+1), fill=t.MUTED, font=(MONO, 8))
        for row, layer in enumerate(reversed(scene.layers)):
            y = RULER + row * ROW + ROW / 2
            for f in layer.cels:
                x = f * self.cell + self.cell / 2
                cv.create_oval(x-3, y-3, x+3, y+3, fill=t.TEAL, outline="")
            for f in layer.keys:
                x = f * self.cell + self.cell / 2 + (4 if f in layer.cels else 0)
                cv.create_polygon(x, y-5, x+5, y, x, y+5, x-5, y, fill=t.LILAC)
        self.draw_playhead()
