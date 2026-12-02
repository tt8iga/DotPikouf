"""Editor sidebars for tools, the shared palette, tile assets, and layers."""

from .i18n import tr

import tkinter as tk
from tkinter import colorchooser

from PIL import Image, ImageTk

from .render import put_indexed
from . import theme as t
from .theme import UI, Scrollbar, box, button, divider, label

TOOLS = (("pencil", "✎", "ペン", "B"), ("erase", "◩", "消しゴム", "E"),
         ("fill", "◈", "塗りつぶし", "F"), ("line", "╱", "直線", "L"),
         ("pick", "⊙", "スポイト", "I"), ("select", "▧", "範囲選択", "M"))

def section(parent, title, btn=None):
    outer = box(parent)
    outer.pack(fill="x", padx=12, pady=(9, 3))
    label(outer, title, size=10, bold=True).pack(side="left")
    if btn:
        button(outer, btn[0], btn[1], "quiet", compact=True).pack(side="right")
    return outer

class ToolsPanel:
    def __init__(self, parent, app):
        self.app = app
        self.panel = box(parent, width=172)
        self.panel.pack_propagate(False)
        self.dock_handle = app.dock_grip(section(self.panel, tr('描画ツール')), "tools")
        body = box(self.panel)
        body.pack(fill="x", padx=10, pady=(1, 9))
        self.tool_buttons = {}
        for i, (mode, symbol, name, key) in enumerate(TOOLS):
            widget = button(body, f"{symbol} {tr(name)}", lambda m=mode: app.set_tool(m), compact=True, anchor="w")
            widget.grid(row=i, column=0, sticky="ew", pady=1, padx=2)
            shortcut = app.preferences["shortcuts"][mode]
            label(body, shortcut if len(shortcut)<=5 else "…", fg=t.DIM, size=8, mono=True).grid(row=i, column=1, sticky="e", padx=(4, 3))
            self.tool_buttons[mode] = widget
        body.columnconfigure(0, weight=1)
        divider(self.panel).pack(fill="x", padx=11)
        section(self.panel, tr('パレット'), ("＋", self.add_color))
        self.swatches = tk.Canvas(self.panel, bg=t.PANEL, bd=0, width=148, height=100, highlightthickness=0, cursor="hand2")
        self.swatches.pack(padx=10)
        self.swatches.bind("<Button-1>", self.pick)
        self.swatches.bind("<Double-Button-1>", self.change_color)
        self.swatches.bind("<Button-3>", self.change_color)
        self.selected_color = label(self.panel, "", fg=t.MUTED, size=9, mono=True)
        self.selected_color.pack(fill="x", padx=13, pady=(1, 6))
        divider(self.panel).pack(fill="x", padx=11)
        section(self.panel, tr('タイル'), ("＋", lambda: app.tile_dialog()))
        wrap = box(self.panel)
        self.tileview = tk.Canvas(wrap, bg=t.PANEL, bd=0, height=36, highlightthickness=0, cursor="hand2")
        self.tileview.pack(side="left", fill="both", expand=True)
        bar = Scrollbar(wrap, orient="vertical", command=self.tileview.yview)
        bar.pack(side="right", fill="y")
        self.tileview.configure(yscrollcommand=bar.set, yscrollincrement=31)
        self.tileview.bind("<Button-1>", self.pick_tile)
        self.tileview.bind("<Double-Button-1>", self.change_tile)
        self.tileview.bind("<MouseWheel>", lambda event: self.tileview.yview_scroll(-int(event.delta/120), "units"))
        button(self.panel, tr('タイルを編集'), lambda: app.tile_dialog(app.tile) if app.tile else app.tile_dialog(), compact=True).pack(
            side="bottom", fill="x", padx=12, pady=(0, 8))
        self.tile_label = label(self.panel, "", fg=t.MUTED, size=8)
        self.tile_label.pack(side="bottom", fill="x", padx=14, pady=(0, 3))
        wrap.pack(fill="both", expand=True, padx=11, pady=(0, 3))
        self.tile_images = []

    def paint_tools(self):
        for mode, widget in self.tool_buttons.items():
            active = self.app.tool == mode
            bg = t.SELECTED if active else t.RAISED
            widget.configure(bg=bg, fg=t.ACCENT if active else t.INK, highlightbackground=bg)

    def paint_palette(self):
        scene, color, cv = self.app.scene, self.app.color, self.swatches
        cv.delete("all")
        # Eight columns keep common 32-color palettes compact.
        total = len(scene.palette) + 1
        cv.configure(height=((total + 7) // 8) * 18 + 2)
        for i, shade in enumerate(["#5c6473", *scene.palette]):
            x, y = (i % 8) * 18 + 2, (i // 8) * 18 + 2
            cv.create_rectangle(x, y, x + 15, y + 15, fill=shade, outline=t.ACCENT if i == color else t.BORDER,
                                width=2 if i == color else 1)
            if i == 0:
                cv.create_line(x+2, y+13, x+13, y+2, fill="#d5d8e1")
        current = scene.palette[color - 1].upper() if color else tr('透明')
        self.selected_color.configure(text=f"{color:02d}    {current}")

    def palette_index(self, e):
        if not 0 <= e.x - 2 < 144 or e.y < 2:
            return None
        return ((e.y - 2) // 18) * 8 + (e.x - 2) // 18

    def pick(self, e):
        index = self.palette_index(e)
        if index is not None and index <= len(self.app.scene.palette):
            self.app.set_color(index)

    def change_color(self, e):
        index = self.palette_index(e)
        if index and index <= len(self.app.scene.palette):
            self.open_color(index)

    def add_color(self):
        if len(self.app.scene.palette) >= 64:
            self.app.say(tr('パレットは64色までです'))
        else:
            self.open_color(len(self.app.scene.palette) + 1)

    def open_color(self, index):
        app = self.app
        app.pause()
        app.modal_depth += 1
        try:
            color = app.scene.palette[min(index, len(app.scene.palette))-1]
            _, picked = colorchooser.askcolor(color=color, title=tr('パレットの色'), parent=app.root)
        finally:
            app.modal_depth -= 1
        if picked:
            app.perform({"op":"palette.set", "index":index, "color":picked})
            app.set_color(index)

    def paint_tiles(self):
        cv, scene = self.tileview, self.app.scene
        cv.delete("all")
        self.tile_images.clear()
        cv.configure(scrollregion=(0, 0, 132, max(31, (len(scene.tiles) + 3) // 4 * 31)))
        for i, tile in enumerate(scene.tiles):
            x, y = (i % 4) * 33 + 2, i // 4 * 31 + 2
            cv.create_rectangle(x, y, x + 27, y + 26, fill=t.STAGE, outline=t.ACCENT if tile.id == self.app.tile else t.BORDER)
            indexed = put_indexed(Image.frombytes("P", (scene.tile_size, scene.tile_size), bytes(tile.pixels)), scene)
            thumb = indexed.convert("RGBA").resize((22, 22), Image.Resampling.NEAREST)
            pic = ImageTk.PhotoImage(thumb)
            self.tile_images.append(pic)
            cv.create_image(x + 3, y + 2, image=pic, anchor="nw")
        self.tile_label.configure(text=(scene.tile(self.app.tile).name[:11] if self.app.tile else tr('タイルを作成できます'))
                                  + f"　{scene.tile_size}×{scene.tile_size}")

    def tile_index(self, e):
        col, row = e.x // 33, int(self.tileview.canvasy(e.y)) // 31
        if 0 <= col < 4 and 0 <= row * 4 + col < len(self.app.scene.tiles):
            return self.app.scene.tiles[row * 4 + col].id
        return None

    def pick_tile(self, e):
        tile = self.tile_index(e)
        if tile:
            self.app.tile = tile
            self.paint_tiles()

    def change_tile(self, e):
        tile = self.tile_index(e)
        if tile:
            self.app.tile_dialog(tile)

    def refresh(self):
        self.paint_tools()
        self.paint_palette()
        self.paint_tiles()

class Inspector:
    def __init__(self, parent, app):
        self.app = app
        self.panel = box(parent, width=228)
        self.panel.pack_propagate(False)
        self.dock_handle = app.dock_grip(section(self.panel, tr('レイヤー'), ("＋", app.layer_dialog)), "inspector")
        row = box(self.panel, t.STAGE)
        row.pack(fill="both", expand=True, padx=11, pady=(2, 4))
        self.layer_list = tk.Listbox(row, height=5, bg=t.STAGE, fg=t.INK, selectbackground=t.SELECTED,
                                     selectforeground=t.INK, relief="flat", bd=0, highlightthickness=1,
                                     highlightbackground=t.BORDER, highlightcolor=t.ACCENT, exportselection=False,
                                     activestyle="none", font=(UI, 9))
        self.layer_list.pack(side="left", fill="both", expand=True)
        scrollbar = Scrollbar(row, orient="vertical", command=self.layer_list.yview)
        scrollbar.pack(side="right", fill="y")
        self.layer_list.configure(yscrollcommand=scrollbar.set)
        self.layer_list.bind("<<ListboxSelect>>", self.change_selection)
        self.layer_list.bind("<Double-Button-1>", lambda _: app.layer_properties())
        actions = box(self.panel)
        actions.pack(fill="x", padx=11, pady=(0, 6))
        self.visible = button(actions, tr('表示'), self.toggle_visible, compact=True)
        self.visible.pack(side="left", padx=(0, 3))
        self.lock = button(actions, tr('固定'), self.toggle_lock, compact=True)
        self.lock.pack(side="left", padx=(0, 3))
        duplicate = button(actions, "⧉", app.duplicate, compact=True)
        duplicate.pack(side="left", padx=(0, 3))
        duplicate.bind("<Enter>", lambda _: app.say(tr('レイヤーを複製') + "  " + app.preferences["shortcuts"]["duplicate"]))
        for text, delta in (("↑", 1), ("↓", -1)):
            button(actions, text, lambda d=delta: self.reorder(d), compact=True).pack(side="left", padx=(0, 3))
        button(actions, "−", app.delete_layer, compact=True).pack(side="right")

        divider(self.panel).pack(fill="x", padx=11)
        section(self.panel, tr('レイヤー設定'), (tr('変更'), app.layer_properties))
        self.layer_info = label(self.panel, "", fg=t.MUTED, size=8, justify="left")
        self.layer_info.pack(fill="x", padx=13, pady=(0, 3))
        self.layer_fx = button(self.panel, tr('レイヤー効果'), app.layer_effects_dialog, compact=True, anchor="w")
        self.layer_fx.pack(fill="x", padx=12, pady=(0, 7))

        divider(self.panel).pack(fill="x", padx=11)
        section(self.panel, tr('シーン効果'), (tr('設定'), app.effects_dialog))
        self.effects = box(self.panel)
        self.effects.pack(fill="x", padx=12, pady=(1, 5))
        self.effect_buttons = {}
        for key, name in (("particles", tr('粒子')), ("light", tr('光源')), ("water", tr('水面反射'))):
            b = button(self.effects, name, lambda k=key: self.toggle_effect(k), compact=True)
            b.pack(side="left", padx=(0, 3))
            self.effect_buttons[key] = b

        divider(self.panel).pack(fill="x", padx=11)
        section(self.panel, tr('作品設定'), (tr('変更'), app.scene_dialog))
        self.project_info = label(self.panel, "", fg=t.MUTED, size=8, justify="left")
        self.project_info.pack(fill="x", padx=13, pady=(0, 8))

    def change_selection(self, _):
        selected = self.layer_list.curselection()
        if selected and selected[0] < len(self.app.scene.layers):
            layer = self.app.scene.layers[-1 - selected[0]]
            if layer.id != self.app.selected:
                self.app.select(layer.id)

    def toggle_visible(self):
        self.app.set_layer({"visible": not self.app.layer.visible})

    def toggle_lock(self):
        self.app.set_layer({"locked": not self.app.layer.locked})

    def reorder(self, shift):
        app, layers = self.app, self.app.scene.layers
        position = min(len(layers) - 1, max(0, layers.index(app.layer) + shift))
        app.perform({"op": "layer.move", "layer": app.selected, "at": position})

    def refresh(self):
        app = self.app
        self.layer_list.delete(0, "end")
        for i, layer in enumerate(reversed(app.scene.layers)):
            dot = "●" if layer.visible else "○"
            typ = "▦" if layer.kind == "tile" else "▰"
            locked = " ⊘" if layer.locked else ""
            self.layer_list.insert("end", f"  {dot}  {typ}  {layer.name}{locked}")
            self.layer_list.itemconfigure(i, fg=(t.INK if layer.id == app.selected else t.MUTED if layer.visible else t.DIM))
            if layer.id == app.selected:
                self.layer_list.selection_set(i)
                self.layer_list.see(i)
        current, scene = app.layer, app.scene
        self.visible.configure(text=tr('非表示') if current.visible else tr('表示'))
        self.lock.configure(text=tr('解除') if current.locked else tr('固定'))
        wrap = tr('有効') if current.wrap else tr('無効')
        self.layer_info.configure(text=tr('位置 {0}, {1}    濃さ {2}%\n倍率 {3}% × {4}%    視差 {5}%\n端の繰り返し {6}', current.x, current.y, current.opacity, current.scale_x, current.scale_y, current.parallax, wrap))
        active = current.effects["motion"]["enabled"] or current.effects["color"]["mode"] != "none"
        self.layer_fx.configure(text=tr('レイヤー効果   ●') if active else tr('レイヤー効果'), fg=t.ACCENT if active else t.INK)
        bg = tr('透明') if not scene.background else scene.palette[scene.background-1].upper()
        self.project_info.configure(text=tr('{0} × {1} px   /   {2} fps\n{3} コマ   /   {4} 秒   /   {5}', scene.width, scene.height, scene.fps, scene.frames, f'{scene.frames / scene.fps:.2f}', bg))
        for key, b in self.effect_buttons.items():
            enabled = app.scene.effects[key]["enabled"]
            b.configure(bg=t.SELECTED if enabled else t.RAISED, fg=t.ACCENT if enabled else t.MUTED,
                        highlightbackground=t.SELECTED if enabled else t.RAISED)
