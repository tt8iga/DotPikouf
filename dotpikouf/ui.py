"""DotPikouf desktop editor. UI and MCP requests share a single history."""

from .i18n import language, loc, set_language, tr

import json
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from PIL import Image

from .clipboard import ImageClipboard
from .commands import History
from .convert import load_image
from .convert_ui import conversion_dialog
from .dialogs import Modal, form, tile_editor
from .export import FORMATS, export
from .mcp import Broker
from .model import MAX_FRAMES, MAX_SIZE, blank, new_id, number, read_scene, save_scene
from .panels import Inspector, TOOLS, ToolsPanel
from . import plugin_actions
from .plugins import PluginRegistry
from .preferences_ui import preferences_window
from .render import import_indexed, layer_image, render, transform
from .sample import sample_scene
from . import settings
from . import VERSION
from .shortcut_defs import DEFAULT_SHORTCUTS, event_shortcuts
from .stage import Stage
from . import theme as t
from .theme import MONO, UI, box, button, divider, label, set_theme
from .timeline import Timeline

EFFECTS = {
    "particles": ("パーティクル", {"enabled":"有効", "count":"粒子数 (1〜180)", "speed":"揺れ幅 (0〜12)",
                                 "color":"パレット色番号", "seed":"配置シード (0〜65535)"}),
    "light": ("光源", {"enabled":"有効", "x":"中心 X", "y":"中心 Y", "radius":"半径 (1〜256)", "strength":"強さ (0〜100)"}),
    "water": ("水面反射", {"enabled":"有効", "line":"水面の高さ Y", "amplitude":"波の強さ (0〜12)",
                       "opacity":"反射の濃さ (0〜100)", "color":"反射のパレット色番号"}),
}
PROJECT_FILES = [("DotPikouf 作品", "*.dotpikouf"), ("旧版作品", "*.totomori"), ("すべてのファイル", "*.*")]
IMAGE_FILES = [("画像", "*.png *.gif *.bmp *.jpg *.jpeg *.webp"), ("すべてのファイル", "*.*")]
SHORTCUT_ACTIONS = {key:action for action,key in DEFAULT_SHORTCUTS.items()}

def localized_filetypes(pairs):
    return [(tr(text),pattern) for text,pattern in pairs]

class Editor:
    def __init__(self, root, file=None):
        self.root = root
        self.preferences = settings.load()
        set_language(self.preferences["language"])
        set_theme(root, self.preferences["theme"])
        rw, rh = root.winfo_screenwidth(), root.winfo_screenheight()
        width, height = min(1336, max(980, rw - 48)), min(870, max(650, rh - 95))
        root.geometry(f"{width}x{height}+{max(4,(rw-width)//2)}+{max(4,(rh-height)//2-20)}")
        root.minsize(960, 640)
        icon = tk.PhotoImage(width=24, height=24)
        icon.put(t.PANEL, to=(0, 0, 24, 24))
        icon.put(t.TEAL, to=(4, 4, 20, 20))
        icon.put(t.PANEL, to=(8, 8, 16, 16))
        icon.put(t.ACCENT, to=(11, 11, 20, 20))
        root.iconphoto(True, icon)
        self.window_icon = icon
        self.file = Path(file) if file else None
        self.is_demo = self.file is None and self.preferences["startup"]=="sample"
        self.history = History(read_scene(self.file) if self.file else
                               sample_scene() if self.is_demo else blank(name=tr('無題'),**self.new_defaults()))
        self.saved_scene = self.scene
        self.selected = self.scene.layers[-1].id
        self.tile = self.scene.tiles[0].id if self.scene.tiles else None
        self.color = 9 if len(self.scene.palette) >= 9 else 1
        self.tool = "pencil"
        self.image_clipboard = ImageClipboard()
        self.reference_image = None
        self.broker = None
        self.frame = 0
        self.playing = False
        self.modal_depth = 0
        self.exporting = False
        self.plugins = PluginRegistry()
        self.plugin_task = False
        self.plugin_jobs = queue.Queue()
        self.jobs = queue.Queue()
        self.job_progress = 0
        self.build()
        self.refresh()
        self.bindings()
        try:
            self.broker = Broker()
            self.mcp_badge.configure(text=tr('●  MCP 待機中'), fg=t.TEAL)
        except OSError as error:
            self.broker = None
            self.mcp_badge.configure(text=tr('○  MCP 接続不可'), fg=t.MUTED)
            self.say(tr('他のウィンドウでMCPが動作中か、接続を開始できませんでした。 ') + str(error))
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(40, self.poll)

    @property
    def scene(self):
        return self.history.scene

    @property
    def layer(self):
        return self.scene.layer(self.selected)

    def build(self):
        root = self.workspace = box(self.root, t.BASE)
        root.pack(fill="both", expand=True)
        top = box(root, t.BASE)
        top.pack(fill="x", padx=15, pady=(9, 8))
        mark = tk.Canvas(top, width=36, height=36, bg=t.BASE, bd=0, highlightthickness=0)
        mark.pack(side="left", padx=(0, 8))
        mark.create_rectangle(2, 2, 33, 33, outline=t.BORDER, fill=t.PANEL)
        mark.create_polygon(9,9,25,9,25,25,9,25,9,21,21,21,21,13,9,13, fill=t.TEAL)
        mark.create_polygon(14,14,18,14,18,18,28,18,28,28,24,28,24,22,14,22, fill=t.ACCENT)
        title = box(top, t.BASE)
        title.pack(side="left", padx=(0, 14))
        label(title, "DotPikouf", bg=t.BASE, size=17, bold=True).pack(anchor="w")
        label(title, tr('ドット絵アニメーション'), bg=t.BASE, fg=t.MUTED, size=7).pack(anchor="w")
        for text, action in ((tr('新規'), self.new), (tr('開く'), self.open), (tr('保存'), self.save), (tr('ドット絵変換'), self.convert_image)):
            button(top, text, action, compact=True).pack(side="left", padx=(0, 4))
        self.undo_button = button(top, tr('↶  元に戻す'), self.undo, "quiet", compact=True)
        self.undo_button.pack(side="left", padx=(6, 3))
        self.redo_button = button(top, tr('↷  やり直す'), lambda: self.undo(True), "quiet", compact=True)
        self.redo_button.pack(side="left")
        self.export_button = button(top, tr('書き出し'), self.export_dialog, "main")
        self.export_button.pack(side="right")
        button(top, "MCP", self.mcp_dialog, compact=True).pack(side="right", padx=7)
        button(top, tr('アプリ設定'), self.preferences_dialog, compact=True).pack(side="right",padx=(4,0))
        theme_label = tr('☾ ダーク') if self.preferences["theme"] == "light" else tr('☼ ライト')
        button(top, theme_label, self.toggle_theme, "quiet", compact=True).pack(side="right")
        self.menu()

        divider(root).pack(fill="x")
        footer = box(root, t.BASE)
        footer.pack(side="bottom", fill="x", padx=12, pady=(4, 4))
        self.status = label(footer, loc("Use Settings to customize shortcuts and panel positions.",
                                        "設定でショートカットやパネルの位置を変更できます。"), bg=t.BASE, fg=t.MUTED, size=8)
        self.status.pack(side="left", fill="x", expand=True)
        self.coord = label(footer, "X  —   Y  —", bg=t.BASE, fg=t.MUTED, size=9, mono=True)
        self.coord.pack(side="right", padx=(11, 1))
        self.mcp_badge = label(footer, "", bg=t.BASE, fg=t.TEAL, size=8)
        self.mcp_badge.pack(side="right", padx=4)
        divider(root).pack(side="bottom", fill="x")
        self.timeline = Timeline(root, self)
        layout = self.preferences["layout"]
        self.timeline.container.pack(side=layout["timeline"], fill="x")
        divider(root).pack(side=layout["timeline"], fill="x")

        body = box(root, t.BASE)
        body.pack(fill="both", expand=True, padx=1, pady=1)
        self.tools = ToolsPanel(body, self)
        self.tools.panel.pack(side=layout["tools"], fill="y", padx=1)
        self.inspector = Inspector(body, self)
        self.inspector.panel.pack(side=layout["inspector"], fill="y", padx=1)
        main = box(body, t.STAGE)
        main.pack(fill="both", expand=True)
        header = box(main)
        header.pack(fill="x")
        names = box(header)
        names.pack(side="left", fill="x", expand=True, padx=15, pady=(6, 6))
        self.title = label(names, "", size=13, bold=True)
        self.title.pack(anchor="w")
        self.metadata = label(names, "", fg=t.MUTED, size=8)
        self.metadata.pack(anchor="w", pady=(0, 1))
        controls = box(header)
        controls.pack(side="right", padx=11)
        button(controls, tr('コピー'), self.copy_pixels, compact=True).pack(side="left", padx=(0,5))
        button(controls, tr('貼り付け'), self.paste_pixels, compact=True).pack(side="left", padx=(0,8))
        button(controls, "−", lambda: self.stage.change_zoom(-1), compact=True).pack(side="left")
        self.zoom_label = label(controls, "100%", fg=t.INK, size=9, mono=True, width=6)
        self.zoom_label.pack(side="left", padx=(4, 1))
        button(controls, "＋", lambda: self.stage.change_zoom(1), compact=True).pack(side="left")
        button(controls, tr('全体'), lambda: self.stage.reset_view(), compact=True).pack(side="left", padx=(5, 0))
        self.grid_button = button(controls, "▦", self.toggle_grid, compact=True)
        self.grid_button.pack(side="left", padx=(5, 0))
        self.stage = Stage(main, self)
        self.stage.pack(fill="both", expand=True)
        self.stage.grid_on = self.preferences["grid"]
        self.grid_button.configure(fg=t.ACCENT if self.stage.grid_on else t.INK)
        self.dock_marker = tk.Frame(root,bg=t.ACCENT,bd=0)

    def dock_grip(self,parent,kind,side="right"):
        grip = label(parent,"⠿",fg=t.DIM,size=13,cursor="fleur")
        grip.pack(side=side,padx=(3,7))
        grip.bind("<Enter>", lambda _:self.say(loc("Drag to move this panel.","ドラッグしてパネルを移動できます。")))
        grip.bind("<B1-Motion>",lambda event:self.preview_dock(kind,event))
        grip.bind("<ButtonRelease-1>",lambda event:self.finish_dock(kind,event))
        return grip

    def dock_target(self,kind,event):
        root = self.workspace
        x,y = event.x_root-root.winfo_rootx(),event.y_root-root.winfo_rooty()
        w,h = root.winfo_width(),root.winfo_height()
        if not (0 <= x < w and 0 <= y < h):
            return None
        if kind=="timeline":
            return "top" if y < h/2 else "bottom"
        return "left" if x < w/2 else "right"

    def preview_dock(self,kind,event):
        self.dock_drag = kind
        target=self.dock_target(kind,event)
        marker=self.dock_marker
        if target is None:
            marker.place_forget()
        elif target in ("left","right"):
            marker.place(relx=0 if target=="left" else 1,rely=.15,relheight=.70,width=5,
                         anchor="nw" if target=="left" else "ne")
        else:
            marker.place(relx=.17,rely=.08 if target=="top" else .94,relwidth=.66,height=5)
        marker.lift()

    def finish_dock(self,kind,event):
        self.dock_marker.place_forget()
        if getattr(self,"dock_drag",None)!=kind:
            return
        self.dock_drag=None
        target=self.dock_target(kind,event)
        layout=self.preferences["layout"]
        if target is not None and layout[kind]!=target:
            try:
                self.change_preferences({**self.preferences,"layout":{**layout,kind:target}})
            except OSError as error:
                self.say(str(error))

    def accelerator(self,default):
        return self.preferences["shortcuts"].get(SHORTCUT_ACTIONS.get(default),"")

    def menu(self):
        old_menu = getattr(self, "menubar", None)
        menu = self.menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menu, tearoff=False)
        for title, fn, key in ((tr('新規'), self.new, "Ctrl+N"), (tr('開く'), self.open, "Ctrl+O"), (tr('保存'), self.save, "Ctrl+S"),
                               (tr('別名で保存'), lambda: self.save(True), "Ctrl+Shift+S"),
                               (tr('画像を読み込む'), self.import_image, "Ctrl+I"), (tr('画像をドット絵に変換'), self.convert_image, ""),
                               (tr('MCPに見せる参照画像を選択'), self.select_reference, ""), (tr('参照画像を解除'), self.clear_reference, ""),
                               (tr('書き出し'), self.export_dialog, "Ctrl+E"),
                               (tr('サンプルを開く'), self.open_sample, ""), (tr('閉じる'), self.close, "")):
            file_menu.add_command(label=title, command=fn, accelerator=self.accelerator(key))
        menu.add_cascade(label=tr('ファイル'), menu=file_menu)
        edit = tk.Menu(menu, tearoff=False)
        edit.add_command(label=tr('元に戻す'), command=self.undo, accelerator=self.accelerator("Ctrl+Z"))
        edit.add_command(label=tr('やり直す'), command=lambda: self.undo(True), accelerator=self.accelerator("Ctrl+Y"))
        edit.add_separator()
        for caption, action, shortcut in (
            (tr('すべて選択'), lambda: self.stage.select_all(), "Ctrl+A"),
            (tr('選択を解除'), lambda: self.stage.clear_selection(), "Ctrl+D"),
            (tr('レイヤー内の絵をコピー'), self.copy_pixels, "Ctrl+C"),
            (tr('合成画像をコピー'), lambda: self.copy_pixels(composite=True), "Ctrl+Shift+C"),
            (tr('切り取り'), self.cut_pixels, "Ctrl+X"), (tr('貼り付け'), self.paste_pixels, "Ctrl+V"),
            (tr('新規レイヤーに貼り付け'), lambda: self.paste_pixels(as_layer=True), "Ctrl+Shift+V"),
            (tr('消去'), self.clear_pixels, "Delete"), (tr('レイヤーを複製'), self.duplicate, "Ctrl+J"),
        ):
            edit.add_command(label=caption, command=action, accelerator=self.accelerator(shortcut))
        edit.add_separator()
        edit.add_command(label=tr('作品設定'), command=self.scene_dialog)
        edit.add_command(label=tr('タイル寸法'), command=self.tile_size_dialog)
        edit.add_command(label=tr('レイヤー効果'), command=self.layer_effects_dialog)
        menu.add_cascade(label=tr('編集'), menu=edit)
        view = tk.Menu(menu, tearoff=False)
        view.add_command(label=tr('ライト / ダーク切り替え'), command=self.toggle_theme)
        view.add_command(label=tr('グリッド表示'), command=self.toggle_grid, accelerator=self.accelerator("G"))
        view.add_command(label=tr('全体表示'), command=lambda: self.stage.reset_view(), accelerator=self.accelerator("0"))
        view.add_command(label=tr('アプリ設定'), command=self.preferences_dialog, accelerator=self.accelerator("Ctrl+,"))
        view.add_command(label=loc("Manage Plug-ins","プラグイン管理"),command=lambda:self.preferences_dialog("plugins"))
        menu.add_cascade(label=loc("View","表示"), menu=view)
        help_menu = tk.Menu(menu, tearoff=False)
        help_menu.add_command(label=tr('MCPの接続設定'), command=self.mcp_dialog)
        help_menu.add_command(label=tr('ショートカット'), command=self.shortcuts,accelerator=self.accelerator("F1"))
        help_menu.add_command(label=loc("About DotPikouf","DotPikoufについて"),
                              command=lambda:self.with_native(messagebox.showinfo,title="DotPikouf",
                                                              message=f"DotPikouf {VERSION}"))
        menu.add_cascade(label=tr('ヘルプ'), menu=help_menu)
        self.root.configure(menu=menu)
        if old_menu is not None:
            old_menu.destroy()

    def bindings(self):
        actions = {
            "new":self.new,"open":self.open,"save":self.save,"save_as":lambda:self.save(True),
            "export":self.export_dialog,"import":self.import_image,"undo":self.undo,"redo":lambda:self.undo(True),
            "copy":self.copy_pixels,"copy_merged":lambda:self.copy_pixels(composite=True),
            "cut":self.cut_pixels,"paste":self.paste_pixels,"paste_layer":lambda:self.paste_pixels(as_layer=True),
            "select_all":lambda:self.stage.select_all(),"clear_selection":lambda:self.stage.clear_selection(),
            "duplicate":self.duplicate,"clear":self.clear_pixels,"play":self.toggle_play,
            "previous":lambda:self.seek(self.frame-1),"next":lambda:self.seek(self.frame+1),"first":lambda:self.seek(0),
            "last":lambda:self.seek(self.scene.frames-1),"grid":self.toggle_grid,"fit":lambda:self.stage.reset_view(),
            "zoom_out":lambda:self.stage.change_zoom(-1),"zoom_in":lambda:self.stage.change_zoom(1),
            "preferences":self.preferences_dialog,"shortcuts":self.shortcuts,
        }
        actions.update({mode: (lambda current=mode: self.set_tool(current)) for mode, _, _, _ in TOOLS})
        bindings = {key:actions[name] for name,key in self.preferences["shortcuts"].items() if key}
        bindings["Escape"] = self.stage.escape
        if self.preferences["shortcuts"]["redo"]=="Ctrl+Y":
            bindings.setdefault("Ctrl+Shift+Z",actions["redo"])

        def run(event):
            if self.modal_depth or event.widget.winfo_class() in ("Entry","Text","Spinbox","TEntry","TCombobox","TSpinbox"):
                return None
            for shortcut in event_shortcuts(event.keysym,event.state):
                action = bindings.get(shortcut)
                if action is not None:
                    if shortcut!="Escape":
                        self.stage.cancel()
                    action()
                    return "break"
            return None

        # Handle editor shortcuts before Button/Listbox defaults. A focused Play
        # button otherwise invokes itself again after Space has toggled playback.
        tag = "DotPikoufShortcuts"
        old_handler = getattr(self,"shortcut_handler",None)
        self.shortcut_handler = self.root.bind_class(tag,"<KeyPress>",run)
        if old_handler:
            self.root.deletecommand(old_handler)

        def attach(widget):
            if tag not in widget.bindtags():
                widget.bindtags((tag,*widget.bindtags()))
            for child in widget.winfo_children():
                attach(child)

        if tag not in self.root.bindtags():
            self.root.bindtags((tag,*self.root.bindtags()))
        attach(self.workspace)

    def toggle_grid(self):
        active = self.stage.toggle_grid()
        self.grid_button.configure(fg=t.ACCENT if active else t.INK)
        self.preferences["grid"] = active
        try:
            settings.save(self.preferences)
        except OSError as error:
            self.say(tr('グリッド設定を保存できませんでした\u3000') + str(error))

    def refresh(self):
        scene = self.scene
        self.frame = min(self.frame, scene.frames - 1)
        if self.selected not in {layer.id for layer in scene.layers}:
            self.selected = scene.layers[-1].id
            self.stage.selection = None
        if self.stage.selection:
            left, top, right, bottom = self.stage.selection
            self.stage.selection = (left, top, min(right, scene.width), min(bottom, scene.height)) if left < scene.width and top < scene.height else None
        if self.tile not in {tile.id for tile in scene.tiles}:
            self.tile = scene.tiles[0].id if scene.tiles else None
        self.color = min(self.color, len(scene.palette))
        dirty = scene is not self.saved_scene
        self.root.title(f"DotPikouf  |  {scene.name}{' *' if dirty else ''}")
        self.title.configure(text=scene.name + ("  *" if dirty else ""))
        self.metadata.configure(text=tr('{0} × {1} px   /   {2} 色   /   {3} 秒ループ', scene.width, scene.height, len(scene.palette), f'{scene.frames / scene.fps:.2f}'))
        self.undo_button.configure(state="normal" if self.history.back else "disabled")
        self.redo_button.configure(state="normal" if self.history.forward else "disabled")
        self.tools.refresh()
        self.inspector.refresh()
        self.timeline.draw()
        self.stage.draw(rebuild=True)

    def say(self, text):
        self.status.configure(text=text)

    def set_color(self, index):
        self.color = index
        self.tools.paint_palette()

    def set_tool(self, mode):
        self.tool = mode
        self.tools.paint_tools()
        shortcut = self.preferences["shortcuts"][mode]
        text = next((tr(name) for code, _, name, _ in TOOLS if code == mode), "")
        if shortcut:
            text += f" ({shortcut})"
        if self.layer.kind == "tile" and mode not in ("erase", "pick", "select"):
            text += tr('  /  タイルを配置します')
        self.say(text)

    def select(self, id_):
        self.stage.cancel()
        if id_ != self.selected:
            self.stage.selection = None
        self.selected = id_
        self.refresh()
        self.say(tr('選択レイヤー\u3000{0}\u3000{1}', self.layer.name, tr('タイルマップ') if self.layer.kind == 'tile' else tr('ピクセル')))

    def apply(self, cmds, label_=None, internal=False):
        self.pause()
        result = self.history.apply(cmds, label_, internal=internal)
        if result["changed"]:
            self.refresh()
            self.say(self.history.back[-1].label + tr('を適用しました'))
        return result

    def perform(self, cmd, label_=None, internal=False):
        try:
            return self.apply([cmd], label_, internal)["changed"]
        except (ValueError, OSError) as error:
            self.say(str(error))
            return False

    def set_layer(self, values):
        self.perform({"op":"layer.set","layer":self.selected,"values":values})

    def undo(self, redo=False):
        self.stage.cancel()
        self.pause()
        result = self.history.step(redo)
        if result["changed"]:
            self.refresh()
            self.say((tr('やり直し') if redo else tr('取り消し')) + f"　{result['label']} ({result['source']})")

    def seek(self, frame):
        self.pause()
        self.frame = max(0, min(self.scene.frames - 1, frame))
        self.stage.draw()
        self.timeline.draw_playhead(ensure=True)

    def pause(self):
        if self.playing:
            self.playing = False
            if self.timer:
                self.root.after_cancel(self.timer)
                self.timer = None
            self.timeline.draw_playhead()

    def toggle_play(self):
        if self.playing:
            self.pause()
            return
        self.stage.cancel()
        self.playing = True
        self.started = time.monotonic() - self.frame / self.scene.fps
        self.timer = None
        self.tick()

    def tick(self):
        if not self.playing:
            return
        scene = self.scene
        now = time.monotonic()
        elapsed = (now - self.started) * scene.fps
        frame = int(elapsed) % scene.frames
        if frame != self.frame:
            self.frame = frame
            self.stage.draw()
        self.timeline.draw_playhead(ensure=True)
        wait = max(4, round((int(elapsed) + 1 - elapsed) * 1000 / scene.fps))
        self.timer = self.root.after(wait, self.tick)

    def with_native(self, fn, **kwargs):
        self.pause()
        self.modal_depth += 1
        try:
            return fn(parent=self.root, **kwargs)
        finally:
            self.modal_depth -= 1

    def confirm_discard(self):
        if self.scene is self.saved_scene:
            return True
        answer = self.with_native(messagebox.askyesnocancel, title=tr('作品を保存'), message=tr('現在の作品を保存しますか？'))
        return answer is not None and (not answer or self.save())

    def replace(self, scene, file=None):
        self.history.replace(scene)
        self.file = file
        self.is_demo = False
        self.saved_scene = scene
        self.frame = 0
        self.selected = scene.layers[-1].id
        self.stage.zoom = 0
        self.stage.pan = [0,0]
        self.stage.selection = None
        self.reference_image = None
        self.refresh()

    def new_defaults(self):
        return {key: self.preferences["new_"+key] for key in ("width", "height", "fps", "frames")}

    def new(self):
        if not self.confirm_discard():
            return
        dimensions = self.new_defaults()
        form(self, tr('新規作品'), tr('幅・高さとも16〜{0}px。', MAX_SIZE),
             [("name",tr('作品名'),tr('無題')),("width",tr('幅'),dimensions["width"]),("height",tr('高さ'),dimensions["height"]),
              ("fps","FPS (1〜20)",dimensions["fps"]),("frames",tr('フレーム数 (1〜{0})', MAX_FRAMES),dimensions["frames"])],
             lambda v: self.replace(blank(**v)), action=tr('作成'))

    def open_sample(self):
        if self.confirm_discard():
            self.pause()
            self.replace(sample_scene())
            self.is_demo = True

    def open(self):
        if not self.confirm_discard():
            return
        name = self.with_native(filedialog.askopenfilename, title=tr('作品を開く'), filetypes=localized_filetypes(PROJECT_FILES))
        if name:
            try:
                self.replace(read_scene(name), Path(name))
                self.say(tr('{0} を開きました', Path(name).name))
            except (OSError, ValueError) as error:
                self.with_native(messagebox.showerror, title=tr('作品を開けません'), message=str(error))

    def save(self, choose=False):
        path = self.file if not choose else None
        if path and path.suffix.lower() == ".totomori":
            path = None
        if not path:
            name = self.with_native(filedialog.asksaveasfilename, title=tr('作品を保存'), initialfile=self.file_label(),
                                    defaultextension=".dotpikouf", filetypes=[(tr('DotPikouf 作品'),"*.dotpikouf")])
            if not name:
                return False
            path = Path(name)
        if path.suffix.lower() != ".dotpikouf":
            path = path.with_name(path.name + ".dotpikouf")
            if path.exists() and not self.with_native(messagebox.askyesno, title=tr('作品を上書き'),
                                                       message=tr('「{0}」を上書きしますか？', path.name)):
                return False
        try:
            save_scene(path, self.scene)
        except OSError as error:
            self.with_native(messagebox.showerror, title=tr('作品を保存できません'), message=str(error))
            return False
        self.file, self.saved_scene = path, self.scene
        self.is_demo = False
        self.refresh()
        self.say(tr('{0} に保存しました', path.name))
        return True

    def file_label(self):
        return "".join("_" if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in self.scene.name).rstrip(" .") or "DotPikouf"

    def import_image(self):
        if self.layer.kind == "tile" or self.layer.locked:
            self.say(tr('画像を読み込むには、ロックしていないピクセルレイヤーを選んでください'))
            return
        loaded = self.choose_image(tr('画像を読み込む'))
        if not loaded:
            return
        _, original = loaded
        pixels = import_indexed(original, self.scene)
        self.perform({"op":"cel.import","layer":self.selected,"frame":self.frame,"pixels":pixels},tr('画像の読み込み'),True)

    def choose_image(self, title):
        path = self.with_native(filedialog.askopenfilename, title=title, filetypes=localized_filetypes(IMAGE_FILES))
        if not path:
            return None
        try:
            return Path(path), load_image(path)
        except (ValueError, OSError, Image.DecompressionBombError) as error:
            self.with_native(messagebox.showerror, title=tr('画像を読み込めません'), message=str(error))
            return None

    def select_reference(self):
        loaded = self.choose_image(tr('MCPに見せる参照画像を選択'))
        if loaded:
            path, image = loaded
            self.reference_image = path.name, image
            self.say(tr('MCP 参照画像\u3000{0}', path.name))

    def clear_reference(self):
        self.reference_image = None
        self.say(tr('MCP参照画像を解除しました'))

    def convert_image(self):
        loaded = self.choose_image(tr('ドット絵に変換する画像を選択'))
        if not loaded:
            return
        path, image = loaded
        def commit(output, new_layer):
            pixels = output.tobytes()
            commands = []
            destination = self.selected
            if new_layer:
                destination = new_id()
                commands.append({"op":"layer.add","id":destination,"name":path.stem.strip()[:75] or tr('変換画像'),
                                 "at":self.scene.layers.index(self.layer)+1})
            # A new conversion layer should show its image even when rewound to the first frame.
            frame = 0 if new_layer else self.frame
            commands.append({"op":"cel.import","layer":destination,"frame":frame,"pixels":pixels})
            self.apply(commands, tr('画像をドット絵に変換'), internal=True)
            if new_layer:
                self.select(destination)
        conversion_dialog(self, image, path.name, commit)

    def copy_pixels(self, composite=False):
        self.pause()
        scene = self.scene
        origin = (0, 0)
        if composite:
            image = render(scene, self.frame)
        else:
            image = layer_image(scene, self.layer, self.frame)
            if self.stage.selection:
                origin = self.stage.selection[:2]
                image = image.crop(self.stage.selection)
        native = self.image_clipboard.copy(image, scene, origin, self.root.winfo_id())
        source = tr('合成画像') if composite else tr('選択範囲') if self.stage.selection else tr('レイヤー内の絵')
        self.say(tr('{0}をコピーしました\u3000{1} × {2} px', source, image.width, image.height) + ("" if native else tr('\u3000アプリ内')))

    def cut_pixels(self):
        if self.layer.kind != "pixel" or self.layer.locked:
            self.say(tr('切り取りにはロックされていないピクセルレイヤーを選んでください'))
            return
        self.copy_pixels()
        self.clear_pixels(tr('切り取り'))

    def clear_pixels(self, label_=None):
        left, top, right, bottom = self.stage.selection or (0, 0, self.scene.width, self.scene.height)
        width, height = right-left, bottom-top
        self.perform({"op":"pixel.paste","layer":self.selected,"frame":self.frame,
                      "x":left,"y":top,"width":width,"height":height,
                      "pixels":bytes(width*height),"keep_under_transparency":False}, label_ or tr('消去'))

    def paste_pixels(self, as_layer=False):
        try:
            pixels, origin = self.image_clipboard.read(self.scene)
            x,y = (self.stage.selection[:2] if self.stage.selection else origin) if not as_layer else origin
            x, y = min(x, self.scene.width-1), min(y, self.scene.height-1)
            commands = []
            destination = self.selected
            if as_layer:
                destination = new_id()
                commands.append({"op":"layer.add","id":destination,"name":tr('貼り付け画像'),
                                 "at":self.scene.layers.index(self.layer)+1})
            commands.append({"op":"pixel.paste","layer":destination,"frame":self.frame,"x":x,"y":y,
                             "width":pixels.width,"height":pixels.height,"pixels":pixels.tobytes()})
            self.apply(commands, tr('新規レイヤーに貼り付け') if as_layer else tr('画像を貼り付け'))
            if as_layer:
                self.select(destination)
        except (ValueError, OSError) as error:
            self.say(str(error))

    def duplicate(self):
        try:
            result = self.apply([{"op":"layer.duplicate","layer":self.selected}])
            self.select(result["results"][0])
        except ValueError as error:
            self.say(str(error))

    def rebuild_theme(self):
        state = self.stage.zoom, self.stage.pan.copy(), self.stage.selection
        was_playing = self.playing
        self.pause()
        prior_language = language()
        set_language(self.preferences["language"])
        if prior_language!=language() and self.is_demo and not self.history.back and not self.history.forward:
            self.history.replace(sample_scene())
            self.saved_scene=self.scene
        self.workspace.destroy()
        set_theme(self.root, self.preferences["theme"])
        self.build()
        self.bindings()
        self.stage.zoom, self.stage.pan, self.stage.selection = state
        self.set_mcp_badge()
        self.refresh()
        if self.exporting:
            self.export_button.configure(state="disabled",text=tr('書き出し中…'))
        if was_playing:
            self.toggle_play()

    def change_preferences(self, values):
        settings.save(values)
        self.preferences = settings.validate(values)
        self.root.after_idle(self.rebuild_theme)

    def toggle_theme(self):
        try:
            self.change_preferences({**self.preferences,
                                     "theme":"light" if self.preferences["theme"] == "dark" else "dark"})
        except OSError as error:
            self.say(tr('テーマを保存できませんでした\u3000') + str(error))

    def preferences_dialog(self,tab="general"):
        preferences_window(self,tab)

    def set_mcp_badge(self):
        self.mcp_badge.configure(text=tr('●  MCP 待機中') if self.broker else tr('○  MCP 接続不可'),
                                 fg=t.TEAL if self.broker else t.MUTED)

    def scene_dialog(self):
        s = self.scene
        form(self, tr('作品設定'), tr('解像度の変更は左上を基準に行います。'),
             [("name",tr('作品名'),s.name),("width",tr('幅 (16〜{0})', MAX_SIZE),s.width),("height",tr('高さ (16〜{0})', MAX_SIZE),s.height),
              ("fps","FPS (1〜20)",s.fps),("frames",tr('フレーム数 (1〜{0})', MAX_FRAMES),s.frames),
              ("background",tr('背景色番号 (0 = 透明)'),s.background),
              ("camera_x",tr('カメラ振幅 X'),s.camera_x),("camera_y",tr('カメラ振幅 Y'),s.camera_y)],
             lambda v: self.apply([{"op":"scene.set","values":v}]))

    def layer_dialog(self):
        types = {tr('ピクセル'):"pixel",tr('タイルマップ'):"tile"}
        def create(v):
            result = self.apply([{"op":"layer.add","name":v["name"],"kind":types[v["kind"]]}])
            self.select(result["results"][0])
        form(self, tr('新規レイヤー'), "", [("name",tr('名前'),tr('レイヤー {0}', len(self.scene.layers) + 1)),("kind",tr('種類'),tr('ピクセル'))],
             create, action=tr('作成'), choices={"kind":types})

    def layer_properties(self):
        l = self.layer
        form(self, tr('レイヤー設定'), tr('倍率は左上を基準に適用します。'),
             [("name",tr('名前'),l.name),("x",tr('位置 X'),l.x),("y",tr('位置 Y'),l.y),("opacity",tr('濃さ (%)'),l.opacity),
              ("scale_x",tr('横の倍率 (25〜400%)'),l.scale_x),("scale_y",tr('縦の倍率 (25〜400%)'),l.scale_y),
              ("parallax",tr('視差 (%)'),l.parallax),("wrap",tr('端の繰り返し'),l.wrap),("visible",tr('表示'),l.visible),("locked",tr('ロック'),l.locked)],
             lambda v: self.apply([{"op":"layer.set","layer":l.id,"values":v}]))

    def delete_layer(self):
        if len(self.scene.layers) <= 1 or self.layer.locked:
            self.perform({"op":"layer.remove","layer":self.selected})
            return
        if self.with_native(messagebox.askyesno, title=tr('レイヤーを削除'), message=tr('「{0}」を削除しますか？', self.layer.name)):
            self.perform({"op":"layer.remove","layer":self.selected})

    def key_dialog(self):
        l, f = self.layer, self.frame
        values = transform(self.scene, l, f)
        title = tr('変形キー\u3000{0}コマ', f + 1)
        def apply(v):
            remove = v.pop("remove")
            self.apply([{"op":"key.set","layer":l.id,"frame":f,"values":None if remove else v}])
        form(self, title, tr('位置・濃さ・倍率を前後のキー間で補間します。'), [
            ("x",tr('位置 X'),values["x"]),("y",tr('位置 Y'),values["y"]),("opacity",tr('濃さ (%)'),values["opacity"]),
            ("scale_x",tr('横の倍率 (%)'),values["scale_x"]),("scale_y",tr('縦の倍率 (%)'),values["scale_y"]),
            ("remove",tr('このキーを削除'),False)], apply)

    def cel_dialog(self):
        l, f = self.layer, self.frame
        if l.kind != "pixel":
            self.say(tr('セルを編集するにはピクセルレイヤーを選んでください'))
            return
        options = {tr('現在の絵を保持'):"hold",tr('空のセルを作成'):"blank",tr('このセルを削除'):"remove"}
        form(self, tr('セル編集\u3000{0}コマ', f + 1), tr('セルの絵は次のセルの直前まで表示します。'),
             [("mode",tr('操作'),tr('現在の絵を保持'))],
             lambda v: self.apply([{"op":"cel.set","layer":l.id,"frame":f,"mode":options[v["mode"]]}]),
             choices={"mode":options})

    def tile_dialog(self, tile=None):
        tile_editor(self, self.scene.tile(tile) if tile else None)

    def tile_size_dialog(self):
        form(self, tr('タイル寸法'), tr('新規タイルの幅と高さを指定します。'), [("size",tr('一辺 (4〜32)'),self.scene.tile_size)],
             lambda v: self.apply([{"op":"tile.size", **v}]))

    def effects_dialog(self):
        menu = Modal(self, tr('シーン効果'), tr('変更する効果を選んでください。'))
        picked = []
        for kind, (title, _) in EFFECTS.items():
            def choose(k=kind):
                picked.append(k)
                menu.window.destroy()
            button(menu.content, tr(title), choose).pack(fill="x", pady=3)
        menu.wait()
        if picked:
            kind = picked[0]
            title, fields = EFFECTS[kind]
            cfg = self.scene.effects[kind]
            form(self, tr(title), "", [(key, tr(name), cfg[key]) for key, name in fields.items()],
                 lambda v: self.apply([{"op":"effect.set","effect":kind,"values":v}]))

    def layer_effects_dialog(self):
        layer = self.layer
        menu = Modal(self, tr('レイヤー効果'), layer.name)
        picked = []
        for kind, title in (("motion",tr('モーションブラー')),("color",tr('色効果'))):
            def choose(k=kind):
                picked.append(k)
                menu.window.destroy()
            button(menu.content, title, choose).pack(fill="x", pady=3)
        plugins = self.plugins.available("effect")
        if plugins:
            options = {f"{item.manifest['name']} [{item.id}]":item.id for item in plugins}
            choice = tk.StringVar(value=next(iter(options)))
            selector = tk.OptionMenu(menu.content,choice,*options)
            selector.configure(bg=t.RAISED,fg=t.INK,activebackground=t.SELECTED,highlightthickness=0)
            selector.pack(fill="x",pady=(9,3))
            def choose_plugin():
                picked.append(("plugin",options[choice.get()]))
                menu.window.destroy()
            button(menu.content,loc("Run Plug-in Effect on Current Cel","現在のセルにプラグイン効果を適用"),
                   choose_plugin,compact=True).pack(fill="x",pady=3)
        menu.wait()
        if not picked:
            return
        kind = picked[0]
        if isinstance(kind,tuple):
            self.run_plugin_effect(kind[1])
            return
        cfg = layer.effects[kind]
        def send(values):
            self.apply([{"op":"layer.effect","layer":layer.id,"effect":kind,"values":values}])
        if kind == "motion":
            names = {"enabled":tr('有効'),"follow_keys":tr('アニメーションの動きに追従'),
                     "x":tr('固定方向 X (-64〜64px)'),"y":tr('固定方向 Y (-64〜64px)'),
                     "samples":tr('残像の段数 (2〜8)'),"strength":tr('残像の濃さ (0〜100%)')}
            form(self, tr('モーションブラー'), tr('静止画でも固定方向の残像を設定できます。'),
                 [(key, name, cfg[key]) for key, name in names.items()], send)
        else:
            modes = {tr('なし'):"none",tr('モノクロ'):"grayscale",tr('セピア'):"sepia",tr('色かぶせ'):"tint"}
            def apply(values):
                send({**values,"mode":modes[values["mode"]]})
            form(self, tr('色効果'), tr('結果は作品の共通パレット内の色に変換されます。'),
                 [("mode",tr('種類'),next(k for k,v in modes.items() if v == cfg["mode"])),
                  ("strength",tr('強さ (0〜100%)'),cfg["strength"]),("color",tr('色かぶせの色番号'),cfg["color"])],
                 apply, choices={"mode":modes})

    def run_plugin_effect(self,identifier):
        if self.plugin_task or self.exporting:
            self.say(loc("Wait for the current job to finish.","処理中のジョブが終わるまでお待ちください。"))
            return False
        if self.layer.kind!="pixel" or self.layer.locked:
            self.say(loc("Select an unlocked pixel layer first.","ロックされていないピクセルレイヤーを選択してください。"))
            return False
        try:
            plugin=self.plugins.get(identifier)
            if not plugin.enabled or plugin.manifest["kind"]!="effect":
                raise ValueError(loc("Enable the plug-in first.","先にプラグインを有効化してください。"))
        except (ValueError,KeyError,OSError) as error:
            self.say(str(error))
            return False
        self.pause()
        scene,layer_id,frame,revision = self.scene,self.selected,self.frame,self.history.revision
        pixels = layer_image(scene,self.layer,frame)
        self.plugin_task=True
        self.say(loc("Running plug-in: ","プラグインを実行中: ")+plugin.manifest["name"])
        def job():
            try:
                result=plugin_actions.effect(plugin,pixels,scene)
            except Exception as error:
                self.plugin_jobs.put((plugin,None,error))
            else:
                self.plugin_jobs.put((plugin,(result,layer_id,frame,revision),None))
        threading.Thread(target=job,daemon=True).start()
        return True

    def report_plugin_fault(self,plugin,error):
        try:
            self.plugins.failed(plugin,error)
        except (OSError,ValueError):
            pass
        self.say(loc("Plug-in stopped: ","プラグインを停止しました: ")+str(error))

    def finish_plugin_effect(self):
        try:
            plugin,result,error=self.plugin_jobs.get_nowait()
        except queue.Empty:
            return
        self.plugin_task=False
        if error is not None:
            self.report_plugin_fault(plugin,error)
            return
        result,layer_id,frame,revision=result
        try:
            current=self.plugins.get(plugin.id)
            if not current.enabled or current.digest!=plugin.digest:
                raise ValueError(loc("The plug-in was disabled or changed. The result was discarded.",
                                     "プラグインが無効化または変更されたため結果を破棄しました。"))
            self.history.expect(revision)
            self.apply([{"op":"cel.import","layer":layer_id,"frame":frame,"pixels":result}],
                       plugin.manifest["name"],internal=True)
        except (ValueError,KeyError,OSError) as issue:
            self.say(str(issue))

    def export_dialog(self):
        if self.exporting or self.plugin_task:
            return
        formats = {kind.upper():kind for kind in FORMATS}
        for plugin in self.plugins.available("codec"):
            formats[f"{plugin.manifest['name']}  (*.{plugin.manifest['extension']})  [{plugin.id}]"]=plugin
        chosen = []
        def choose(v):
            if not 1 <= v["scale"] <= 8:
                raise ValueError(tr('倍率は1〜8で指定してください'))
            chosen.append((formats[v["kind"]],v["scale"]))
        form(self, tr('書き出し'), tr('PNGは表示中のコマ、アニメーションは全コマを書き出します。'),
             [("kind",tr('形式'),"GIF"),("scale",tr('倍率 (1〜8)'),self.preferences["export_scale"])],choose,action=tr('次へ'),choices={"kind":formats})
        if not chosen:
            return
        kind, scale = chosen[0]
        plugin = None if isinstance(kind,str) else kind
        if plugin:
            try:
                latest=self.plugins.get(plugin.id)
                if not latest.enabled or latest.digest!=plugin.digest:
                    raise ValueError(loc("Enable the plug-in first.","先にプラグインを有効化してください。"))
                plugin=latest
            except (ValueError,KeyError,OSError) as error:
                self.say(str(error))
                return
        extension = kind if plugin is None else plugin.manifest["extension"]
        path = self.with_native(filedialog.asksaveasfilename, title=tr('書き出し先'), initialfile=self.file_label(),
                                defaultextension="."+extension, filetypes=[(extension.upper(),"*."+extension)])
        if not path:
            return
        self.exporting = True
        self.export_button.configure(state="disabled", text=tr('書き出し中…'))
        self.say(tr('{0} を書き出しています', extension.upper()))
        scene, frame = self.scene, self.frame
        self.job_progress = 0
        def job():
            try:
                progress=lambda done,total: setattr(self,"job_progress",int(done*100/total))
                if plugin:
                    plugin_actions.codec(plugin,scene,path,scale,frame,progress)
                else:
                    export(scene,path,kind,scale,frame,progress)
            except Exception as error:
                self.jobs.put((False,str(error),plugin))
            else:
                self.jobs.put((True,Path(path).name,plugin))
        threading.Thread(target=job, daemon=True).start()

    def mcp_dialog(self):
        dialog = Modal(self,tr('MCP 接続設定'),tr('DotPikoufを開いたまま、クライアントに設定してください。'))
        exe = str(Path(sys.executable).resolve())
        args = ["--mcp"] if getattr(sys,"frozen",False) else [str(Path(sys.argv[0]).resolve()),"--mcp"]
        examples = {
            "JSON": json.dumps({"mcpServers":{"dotpikouf":{"command":exe,"args":args}}}, ensure_ascii=False, indent=2),
            "Codex TOML": "[mcp_servers.dotpikouf]\ncommand = " + json.dumps(exe, ensure_ascii=False) + "\nargs = " + json.dumps(args, ensure_ascii=False),
        }
        tabs = box(dialog.content)
        tabs.pack(fill="x")
        content = tk.Text(dialog.content, width=62, height=10, wrap="word", bg=t.STAGE, fg=t.INK, bd=5, relief="flat", font=(MONO,9))
        content.pack(fill="both",expand=True,pady=6)
        def show(key):
            content.configure(state="normal")
            content.delete("1.0","end")
            content.insert("1.0",examples[key])
            content.configure(state="disabled")
        for key in examples:
            button(tabs,key,lambda k=key: show(k),compact=True).pack(side="left",padx=(0,5))
        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(content.get("1.0","end-1c"))
            self.say(tr('MCP設定をコピーしました'))
        button(dialog.actions,tr('コピー'),copy,"main",compact=True).pack(side="right")
        show("JSON")
        label(dialog.content, tr('image_view で画像を閲覧。scene_apply の編集は Ctrl+Z で戻せます。'), fg=t.MUTED, size=9).pack(fill="x")
        dialog.wait()

    def shortcuts(self):
        self.preferences_dialog("shortcuts")

    def on_mcp_change(self, result):
        self.pause()
        self.refresh()
        self.say("MCP　" + (result.get("label") or self.history.back[-1].label))

    def poll(self):
        if self.broker and not self.stage.stroke and self.stage.marquee_start is None and not self.modal_depth:
            self.broker.drain(self.history, lambda: (self.frame,self.selected,self.reference_image),self.on_mcp_change)
        if self.plugin_task and not self.stage.stroke and not self.modal_depth:
            self.finish_plugin_effect()
        if self.exporting:
            try:
                ok, message, plugin = self.jobs.get_nowait()
            except queue.Empty:
                self.export_button.configure(text=tr('書き出し {0}%', self.job_progress))
            else:
                self.exporting = False
                self.export_button.configure(state="normal",text=tr('書き出し'))
                self.say(tr('{0} に書き出しました', message) if ok else tr('書き出しに失敗しました\u3000{0}', message))
                if not ok:
                    if plugin:
                        self.report_plugin_fault(plugin,message)
                    self.with_native(messagebox.showerror,title=tr('書き出しに失敗しました'),message=message)
        self.root.after(40,self.poll)

    def close(self):
        if self.plugin_task:
            self.say(loc("Wait for the plug-in to finish.","プラグインの実行が終わるまでお待ちください。"))
            return
        if self.exporting:
            self.say(tr('書き出しが終わるまでお待ちください'))
            return
        if self.confirm_discard():
            self.root.destroy()
