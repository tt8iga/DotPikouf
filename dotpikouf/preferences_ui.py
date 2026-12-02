"""One settings window for preferences, shortcuts, workspace layout and plug-ins."""

import tkinter as tk
from tkinter import ttk

from . import settings
from . import theme as t
from .dialogs import Modal
from .i18n import loc, tr
from .model import number
from .plugin_ui import PluginPanel
from .shortcut_defs import DEFAULT_SHORTCUTS, KEYS, conflicts, normalize
from .theme import box, button, check, entry, label


def choice(parent,name,value,items,row):
    locator = {title:key for key,title in items.items()}
    var = tk.StringVar(value=items[value])
    label(parent,name,fg=t.MUTED).grid(row=row,column=0,sticky="w",padx=(0,20),pady=4)
    widget = ttk.Combobox(parent,textvariable=var,values=list(locator),state="readonly",width=20)
    widget.grid(row=row,column=1,sticky="w",pady=4)
    return lambda: locator[var.get()]


def general_page(page,app,popup):
    prefs=app.preferences
    fields = {
        "language":choice(page,loc("Language","言語"),prefs["language"],{"en":"English","ja":"日本語"},0),
        "theme":choice(page,tr("テーマ"),prefs["theme"],{"dark":tr("ダーク"),"light":tr("ライト")},1),
        "startup":choice(page,tr("起動時の作品"),prefs["startup"],{"sample":tr("サンプル"),"blank":tr("空の作品")},2),
    }
    grid = tk.BooleanVar(value=prefs["grid"])
    check(page,tr("グリッド表示"),grid).grid(row=3,column=0,columnspan=2,sticky="w",pady=(3,8))
    fields["grid"] = grid.get
    for row, (key,caption) in enumerate((
        ("new_width",tr("新規作品の幅 (16〜512)")),("new_height",tr("新規作品の高さ (16〜512)")),
        ("new_fps",tr("新規作品のFPS (1〜20)")),("new_frames",tr("新規作品のフレーム数 (1〜240)")),
        ("export_scale",tr("書き出しの初期倍率 (1〜8)")),
    ),4):
        var = tk.StringVar(value=str(prefs[key]))
        label(page,caption,fg=t.MUTED).grid(row=row,column=0,sticky="w",padx=(0,20),pady=4)
        entry(page,var,width=9).grid(row=row,column=1,sticky="w",pady=4)
        def get(v=var,k=key,title=caption):
            try:
                value = int(v.get(),10)
            except ValueError:
                raise ValueError(tr("{0}には整数を入力してください",title)) from None
            return number(value,*settings.LIMITS[k],title)
        fields[key]=get
    label(page,tr("このPCの settings.json に保存されます。"),fg=t.DIM,size=9).grid(row=9,column=0,columnspan=2,sticky="w",pady=(7,0))
    quick=box(page)
    quick.grid(row=10,column=0,columnspan=2,sticky="w",pady=(8,0))
    def open_details(action):
        action()
        if popup.window.winfo_exists():
            popup.window.grab_set()
    for title,action in ((tr("作品設定"),app.scene_dialog),(tr("MCP 接続設定"),app.mcp_dialog)):
        button(quick,title,lambda fn=action:open_details(fn),compact=True).pack(side="left",padx=(0,6))
    return fields


class LayoutPanel:
    def __init__(self,page,layout):
        self.values=layout.copy()
        self.combos={}
        label(page,loc("Drag a panel's ⠿ handle in the editor to move it.",
                       "画面上の ⠿ をドラッグしてパネルを移動できます。"),
              fg=t.MUTED).grid(row=0,column=0,columnspan=2,sticky="w",pady=(0,12))
        sides={"left":loc("Left","左"),"right":loc("Right","右"),
               "top":loc("Top","上"),"bottom":loc("Bottom","下")}
        for row,(key,title) in enumerate((("tools",tr("描画ツール")),("inspector",loc("Inspector","インスペクター")),
                                          ("timeline",tr("タイムライン"))),1):
            valid=("top","bottom") if key=="timeline" else ("left","right")
            choices={side:sides[side] for side in valid}
            label(page,title,fg=t.MUTED).grid(row=row,column=0,sticky="w",padx=(0,24),pady=6)
            var=tk.StringVar(value=choices[layout[key]])
            combo=ttk.Combobox(page,textvariable=var,values=list(choices.values()),state="readonly",width=18)
            combo.grid(row=row,column=1,sticky="w",pady=6)
            self.combos[key]=(var,choices)
        button(page,loc("Restore Default Layout","既定のレイアウトに戻す"),
               lambda:self.set(settings.DEFAULT_LAYOUT),compact=True).grid(row=5,column=0,columnspan=2,sticky="w",pady=12)

    def set(self,layout):
        for key,(var,choices) in self.combos.items():
            var.set(choices[layout[key]])

    def get(self):
        return {key:next(value for value,title in choices.items() if title==var.get())
                for key,(var,choices) in self.combos.items()}


class ShortcutPanel:
    def __init__(self,page,values,error):
        self.page=page
        self.error=error
        self.values=values.copy()
        self.action=None
        search=tk.StringVar()
        row=box(page)
        row.pack(fill="x",pady=(0,6))
        label(row,loc("Search","検索"),fg=t.MUTED).pack(side="left",padx=(0,10))
        entry(row,search,width=26).pack(side="left")
        button(row,loc("Reset All","すべて既定に戻す"),self.reset_all,compact=True).pack(side="right")
        self.search=search
        listing=box(page,t.STAGE)
        listing.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(listing,columns=("command","keys"),show="headings",height=12,selectmode="browse")
        self.tree.heading("command",text=loc("Command","操作"))
        self.tree.heading("keys",text=loc("Shortcut","ショートカット"))
        self.tree.column("command",width=332,anchor="w")
        self.tree.column("keys",width=160,anchor="w")
        scroll=ttk.Scrollbar(listing,orient="vertical",command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left",fill="both",expand=True)
        scroll.pack(side="right",fill="y")
        self.tree.bind("<<TreeviewSelect>>",self.select)
        controls=box(page)
        controls.pack(fill="x",pady=(9,4))
        self.key=tk.StringVar()
        self.input=entry(controls,self.key,width=19)
        self.input.pack(side="left",padx=(0,6))
        self.input.bind("<Return>",lambda _:self.update_key() or "break")
        button(controls,loc("Set Shortcut","割り当て"),self.update_key,compact=True).pack(side="left",padx=3)
        button(controls,loc("Reset Selected","選択項目を戻す"),self.reset_one,compact=True).pack(side="left",padx=3)
        label(page,loc("Example: Ctrl+Shift+E. Leave the field empty to disable a shortcut.",
                       "例: Ctrl+Shift+E。割り当てを空欄にすると無効になります。"),fg=t.DIM,size=9).pack(anchor="w")
        search.trace_add("write",lambda *_:self.draw())
        self.draw()

    def draw(self):
        current=self.action
        term=self.search.get().strip().casefold()
        self.tree.delete(*self.tree.get_children())
        for action,(_,english,japanese) in KEYS.items():
            name=loc(english,japanese)
            key=self.values[action]
            if not term or term in f"{name} {key}".casefold():
                self.tree.insert("","end",iid=action,values=(name,key or "—"))
        if current and self.tree.exists(current):
            self.tree.selection_set(current)

    def select(self,_):
        selected=self.tree.selection()
        if selected:
            self.action=selected[0]
            self.key.set(self.values[self.action])

    def update_key(self):
        if not self.action:
            return
        try:
            self.values[self.action]=normalize(self.key.get())
        except ValueError as error:
            self.error.configure(text=str(error))
            return
        self.error.configure(text="")
        self.draw()

    def reset_one(self):
        if self.action:
            self.values[self.action]=DEFAULT_SHORTCUTS[self.action]
            self.draw()

    def reset_all(self):
        self.values=DEFAULT_SHORTCUTS.copy()
        self.draw()

    def get(self):
        duplicates=conflicts(self.values)
        if duplicates:
            keys=", ".join(duplicates)
            raise ValueError(loc("Resolve duplicate shortcuts: ","重複するショートカットを解消してください: ")+keys)
        return self.values.copy()


def preferences_window(app,initial="general"):
    popup=Modal(app,tr("アプリ設定"),loc("Customize the editor on this computer.","このPCでの編集環境を設定します。"))
    notebook=ttk.Notebook(popup.content)
    notebook.pack(fill="both",expand=True)
    pages={}
    for key,title in (("general",loc("General","一般")),("shortcuts",tr("ショートカット")),
                      ("layout",loc("Layout","レイアウト")),("plugins",loc("Plug-ins","プラグイン"))):
        shell=box(notebook,width=575,height=386)
        shell.pack_propagate(False)
        page=box(shell)
        page.pack(fill="both",expand=True,padx=14,pady=12)
        notebook.add(shell,text=title)
        pages[key]=(shell,page)
    general=general_page(pages["general"][1],app,popup)
    layout=LayoutPanel(pages["layout"][1],app.preferences["layout"])
    shortcuts=ShortcutPanel(pages["shortcuts"][1],app.preferences["shortcuts"],popup.error)

    def use_layout(data):
        layout.set(data)
        notebook.select(pages["layout"][0])

    PluginPanel(pages["plugins"][1],app,popup,use_layout)
    def save_all():
        values={key:get() for key,get in general.items()}
        values.update(shortcuts=shortcuts.get(),layout=layout.get())
        app.change_preferences(values)
    popup.accept(tr("保存"),save_all)
    notebook.select(pages[initial][0])
    popup.wait()
