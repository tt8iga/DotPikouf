"""Shared desktop color and widget styles."""

import tkinter as tk
from tkinter import ttk

DARK = dict(BASE="#171c25", PANEL="#202631", RAISED="#2b3240", BORDER="#374050", STAGE="#11161e",
            INK="#efeef0", MUTED="#b2bacb", DIM="#8995a9", ACCENT="#f4b583", SELECTED="#3c3340",
            TEAL="#94c7b7", LILAC="#c8b0db", DANGER="#f3a2a0", ACTION_TEXT="#161a24",
            ACTION_HOVER="#ffd1a9", FRAME="#0b1017", CHECKER_A="#253041", CHECKER_B="#334054",
            DOTS="#242c38", GRID="#747d8b")
LIGHT = dict(BASE="#e8ebee", PANEL="#f7f7f6", RAISED="#e5e8ee", BORDER="#bec7d3", STAGE="#dce3ea",
             INK="#1b2431", MUTED="#435269", DIM="#52647b", ACCENT="#82370f", SELECTED="#f1dfd2",
             TEAL="#206750", LILAC="#61458a", DANGER="#942747", ACTION_TEXT="#ffffff",
             ACTION_HOVER="#67300f", FRAME="#b5c3d1", CHECKER_A="#edf0f3", CHECKER_B="#c8d2de",
             DOTS="#aebcca", GRID="#4f6074")
globals().update(DARK)
UI = "Yu Gothic UI"
MONO = "Consolas"

def set_theme(root, name="dark"):
    globals().update(LIGHT if name == "light" else DARK)
    root.configure(bg=BASE)
    root.option_add("*Font", (UI, 10))
    root.option_add("*insertBackground", INK)
    root.option_add("*selectBackground", SELECTED)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TScrollbar", background=RAISED, bordercolor=PANEL, troughcolor=STAGE,
                    arrowcolor=MUTED, lightcolor=RAISED, darkcolor=RAISED, width=11)
    style.configure("TProgressbar", background=ACCENT, bordercolor=PANEL, troughcolor=STAGE)
    style.configure("TNotebook", background=PANEL,bordercolor=BORDER,lightcolor=PANEL,darkcolor=PANEL)
    style.configure("TNotebook.Tab", background=RAISED,foreground=INK,padding=(12,6))
    style.map("TNotebook.Tab",background=[("selected",SELECTED)],foreground=[("selected",ACCENT)])
    style.configure("Treeview",background=STAGE,fieldbackground=STAGE,foreground=INK,rowheight=23,
                    bordercolor=BORDER,lightcolor=STAGE,darkcolor=STAGE)
    style.configure("Treeview.Heading",background=RAISED,foreground=INK,relief="flat")
    style.map("Treeview",background=[("selected",SELECTED)],foreground=[("selected",INK)])
    style.configure("TCombobox",background=RAISED,fieldbackground=STAGE,foreground=INK,arrowcolor=INK,bordercolor=BORDER)
    style.map("TCombobox",fieldbackground=[("readonly",STAGE)],foreground=[("readonly",INK)])

def box(parent, bg=None, **kwargs):
    return tk.Frame(parent, bg=bg or PANEL, bd=0, **kwargs)

def label(parent, text="", bg=None, fg=None, size=10, bold=False, mono=False, **kwargs):
    return tk.Label(parent, text=text, bg=bg or PANEL, fg=fg or INK, bd=0, anchor="w",
                    font=(MONO if mono else UI, size, "bold" if bold else "normal"), **kwargs)

def button(parent, text, command, tone="default", compact=False, **kwargs):
    bg, fg, active = {
        "main": (ACCENT, ACTION_TEXT, ACTION_HOVER),
        "active": (SELECTED, ACCENT, RAISED),
        "quiet": (PANEL, MUTED, RAISED),
        "default": (RAISED, INK, BORDER),
    }[tone]
    return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=active,
                     activeforeground=fg, disabledforeground=DIM, relief="flat", bd=0,
                     padx=7 if compact else 12, pady=2 if compact else 4, cursor="hand2",
                     highlightthickness=1, highlightbackground=bg, highlightcolor=ACCENT,
                     font=(UI, 9, "bold" if tone == "main" else "normal"), **kwargs)

def divider(parent, bg=None):
    return tk.Frame(parent, bg=bg or BORDER, height=1, bd=0)

def entry(parent, variable, width=7, **kwargs):
    return tk.Entry(parent, textvariable=variable, width=width, bg=STAGE, fg=INK, relief="flat",
                    bd=5, highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT, **kwargs)

def check(parent, text, variable, bg=None, command=None):
    bg = bg or PANEL
    return tk.Checkbutton(parent, text=text, variable=variable, command=command, bg=bg, fg=INK,
                          activebackground=bg, activeforeground=INK, selectcolor=RAISED, bd=0,
                          highlightthickness=1, highlightbackground=bg, highlightcolor=ACCENT,
                          cursor="hand2", font=(UI, 9))

class Scrollbar(tk.Canvas):
    def __init__(self, parent, orient, command):
        horizontal = orient == "horizontal"
        super().__init__(parent, width=8, height=8, bg=STAGE, bd=0, highlightthickness=0)
        self.axis = 0 if horizontal else 1
        self.action = command
        self.fractions = (0., 1.)
        self.drag = None
        self.bind("<Configure>", lambda _: self.draw())
        self.bind("<Button-1>", self.press)
        self.bind("<B1-Motion>", self.move)
        self.bind("<ButtonRelease-1>", self.release)

    def set(self, first, last):
        self.fractions = (float(first), float(last))
        self.draw()

    def dimensions(self):
        return self.winfo_width(), self.winfo_height()

    def thumb(self):
        length = self.dimensions()[self.axis]
        first, last = self.fractions
        return first * length, last * length

    def draw(self):
        self.delete("all")
        if self.fractions == (0., 1.):
            return
        a, b = self.thumb()
        width, height = self.dimensions()
        if self.axis == 0:
            points = (a, 2, max(a+2, b), height-1)
        else:
            points = (2, a, width-1, max(a+2, b))
        self.create_rectangle(*points, fill=BORDER if self.drag is None else DIM, outline="")

    def press(self, event):
        if self.fractions == (0., 1.):
            return
        cursor = (event.x, event.y)[self.axis]
        start, end = self.thumb()
        if start <= cursor <= end:
            self.drag = cursor - start
            self.draw()
        else:
            self.action("scroll", 1 if cursor > end else -1, "pages")

    def move(self, event):
        if self.drag is not None:
            cursor = (event.x, event.y)[self.axis]
            length = max(1, self.dimensions()[self.axis])
            max_first = 1 - (self.fractions[1] - self.fractions[0])
            self.action("moveto", min(max_first, max(0, (cursor - self.drag) / length)))

    def release(self, _):
        self.drag = None
        self.draw()
