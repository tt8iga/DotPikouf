"""Trust review and controls for installed plug-ins."""

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import theme as t
from .dialogs import Modal, form
from .i18n import loc, tr
from .plugins import API_VERSION
from .theme import box, button, label


class PluginPanel:
    def __init__(self,page,app,settings_window,use_layout):
        self.app=app
        self.popup=settings_window
        self.use_layout=use_layout
        self.registry=app.plugins
        self.identifier=None
        header=box(page)
        header.pack(fill="x")
        label(header,f"API {API_VERSION}",fg=t.ACCENT,mono=True,bold=True).pack(side="left")
        button(header,loc("Install ZIP…","ZIPを追加…"),self.install,"main",compact=True).pack(side="right")
        self.tree=ttk.Treeview(page,columns=("name","kind","state"),show="headings",height=6,selectmode="browse")
        for column,caption,width in (("name",loc("Plug-in","プラグイン"),255),("kind",loc("Kind","種類"),89),
                                     ("state",loc("Status","状態"),155)):
            self.tree.heading(column,text=caption)
            self.tree.column(column,width=width,anchor="w")
        self.tree.pack(fill="x",pady=(9,7))
        self.tree.bind("<<TreeviewSelect>>",lambda _:self.describe())
        self.detail=label(page,"",fg=t.MUTED,wraplength=508,justify="left",size=9)
        self.detail.pack(fill="x",pady=(0,4))
        row=box(page)
        row.pack(fill="x",pady=(4,0))
        self.trust_button=button(row,loc("Review Trust","信頼を確認"),self.review,compact=True)
        self.enable_button=button(row,loc("Enable","有効化"),self.toggle,compact=True)
        self.settings_button=button(row,tr("設定"),self.configure,compact=True)
        self.use_button=button(row,loc("Use…","使用…"),self.use,compact=True)
        self.remove_button=button(row,loc("Remove","削除"),self.remove,"quiet",compact=True)
        for widget in (self.trust_button,self.enable_button,self.settings_button,self.use_button,self.remove_button):
            widget.pack(side="left",padx=(0,4))
        self.draw()

    def kind_label(self,kind):
        return {"effect":loc("Effect","エフェクト"),"codec":loc("Codec","コーデック"),"layout":loc("Layout","レイアウト")}[kind]

    def status_label(self,plugin):
        if plugin.last_error:
            return loc("Faulted · Off","障害発生・オフ")
        if plugin.enabled:
            return loc("On","オン")
        if plugin.trusted:
            return loc("Trusted · Off","信頼済み・オフ")
        return loc("Untrusted · Off","未承認・オフ")

    def safe_get(self,identifier):
        try:
            return self.registry.get(identifier)
        except (KeyError,ValueError,OSError,RecursionError):
            return None

    def draw(self,identifier=None):
        self.registry.state=self.registry.load_state()
        self.tree.delete(*self.tree.get_children())
        for pid in sorted(self.registry.state):
            entry=self.safe_get(pid)
            values=(entry.manifest["name"],self.kind_label(entry.manifest["kind"]),self.status_label(entry)) if entry else (pid,"—",loc("Invalid · Off","無効・オフ"))
            self.tree.insert("","end",iid=pid,values=values)
        chosen=identifier if identifier and self.tree.exists(identifier) else next(iter(self.tree.get_children()),None)
        if chosen:
            self.tree.selection_set(chosen)
            self.tree.focus(chosen)
        self.describe()

    def describe(self):
        selection=self.tree.selection()
        self.identifier=selection[0] if selection else None
        plugin=self.safe_get(self.identifier)
        for widget in (self.trust_button,self.enable_button,self.settings_button,self.use_button):
            widget.configure(state="disabled")
        self.remove_button.configure(state="normal" if self.identifier else "disabled")
        if not plugin:
            self.detail.configure(text=loc("Install a ZIP to review it here. New plug-ins are always off.",
                                         "ZIPを追加すると、ここで確認できます。追加直後は常にオフです。") if not self.identifier else
                                  loc("This installation is invalid or was modified. Reinstall it before trusting it.",
                                      "破損または変更されたプラグインです。信頼する前に再インストールしてください。"))
            return
        meta=plugin.manifest
        text=f"{meta['publisher']}   /   v{meta['version']}   /   {meta['runtime']}   /   {plugin.digest[:12]}"
        context=plugin.last_error or meta.get("description","")
        if context:
            text+="\n"+context[:230]
        self.detail.configure(text=text)
        self.trust_button.configure(state="normal",text=loc("Revoke Trust","信頼を解除") if plugin.trusted else loc("Review Trust","信頼を確認"))
        self.enable_button.configure(state="normal" if plugin.trusted else "disabled",
                                     text=loc("Disable","無効化") if plugin.enabled else loc("Enable","有効化"))
        self.settings_button.configure(state="normal" if plugin.trusted and meta.get("settings") else "disabled")
        self.use_button.configure(state="normal" if plugin.enabled and meta["kind"] in ("effect","layout") else "disabled",
                                  text=loc("Apply Layout","レイアウトを適用") if meta["kind"]=="layout" else loc("Run Effect","効果を実行"))

    def guard(self, action):
        try:
            action()
        except (OSError,ValueError,KeyError,RecursionError) as error:
            self.popup.error.configure(text=str(error))

    def install(self):
        path=filedialog.askopenfilename(parent=self.popup.window,title=loc("Install a Plug-in Package","プラグインパッケージを追加"),
                                        filetypes=[(loc("Plug-in ZIP","プラグインZIP"),"*.zip")])
        if not path:
            return
        def install_package():
            plugin=self.registry.install(path)
            self.draw(plugin.id)
            self.review_dialog(plugin)
        self.guard(install_package)

    def review(self):
        plugin=self.safe_get(self.identifier)
        if not plugin:
            return
        def change():
            if plugin.trusted:
                self.registry.revoke(plugin.id)
                self.draw(plugin.id)
            else:
                self.review_dialog(plugin)
        self.guard(change)

    def review_dialog(self,plugin):
        meta=plugin.manifest
        review=Modal(self.app,loc("Review Plug-in Trust","プラグインの信頼確認"),meta["name"])
        warning=loc(
            "This native executable will run with your Windows user permissions when enabled and invoked. "
            "It runs in a separate process, but this does not restrict its file or network access. Trust only a publisher and build you have verified.",
            "この実行ファイルは有効化して使用したとき、現在のWindowsユーザーの権限で動きます。"
            "別プロセスですが、ファイルやネットワークへのアクセスは制限されません。発行元と配布物を確認できた場合だけ信頼してください."
        ) if meta["runtime"]=="native" else loc(
            "This package uses validated data and contains no executable. Review the publisher and fingerprint before trusting this build.",
            "このパッケージは検証済みのデータを使い、実行ファイルを含みません。発行元とフィンガープリントを確認してください。"
        )
        info=(f"{meta['publisher']} · {meta['id']} · v{meta['version']} · API {meta['api_version']}\n"
              f"SHA-256: {plugin.digest}")
        label(review.content,info,fg=t.MUTED,justify="left",wraplength=495).pack(fill="x",pady=(0,8))
        label(review.content,warning,fg=t.DANGER if meta["runtime"]=="native" else t.MUTED,
              wraplength=495,justify="left").pack(fill="x")
        label(review.content,loc("It stays off until you explicitly enable it.","有効化するまではオフのままです。"),
              fg=t.MUTED).pack(anchor="w",pady=(7,0))
        def trust():
            try:
                self.registry.trust(plugin.id,plugin.digest)
            except (OSError,ValueError,KeyError) as error:
                review.error.configure(text=str(error))
                return
            review.window.destroy()
        button(review.actions,loc("Trust This Build","このビルドを信頼"),trust,"main",compact=True).pack(side="right")
        review.wait()
        if self.popup.window.winfo_exists():
            self.popup.window.grab_set()
        self.draw(plugin.id)

    def toggle(self):
        plugin=self.safe_get(self.identifier)
        if plugin:
            def change():
                self.registry.set_enabled(plugin.id,not plugin.enabled)
                self.draw(plugin.id)
            self.guard(change)

    def configure(self):
        plugin=self.safe_get(self.identifier)
        if not plugin:
            return
        fields=plugin.manifest.get("settings",[])
        choices={item["id"]:item["choices"] for item in fields if item["type"]=="choice"}
        form(self.app,plugin.manifest["name"],loc("Plug-in Settings","プラグイン設定"),
             [(item["id"],item["label"],plugin.values[item["id"]]) for item in fields],
             lambda values:self.registry.configure(plugin.id,values),choices=choices)
        if self.popup.window.winfo_exists():
            self.popup.window.grab_set()
        self.draw(plugin.id)

    def use(self):
        plugin=self.safe_get(self.identifier)
        if not plugin or not plugin.enabled:
            return
        if plugin.manifest["kind"]=="layout":
            self.use_layout(plugin.manifest["layout"])
        elif plugin.manifest["kind"]=="effect":
            if self.app.run_plugin_effect(plugin.id):
                self.popup.window.destroy()

    def remove(self):
        if not self.identifier:
            return
        if messagebox.askyesno(loc("Remove Plug-in","プラグインを削除"),
                               loc("Remove this plug-in from the editor?","エディターからこのプラグインを削除しますか？"),
                               parent=self.popup.window,default="no"):
            def change():
                self.registry.remove(self.identifier)
                self.draw()
            self.guard(change)
