"""Side-by-side image conversion dialog."""

from .i18n import tr

import tkinter as tk

from PIL import Image, ImageTk

from . import theme as t
from .convert import preview_pixelated
from .dialogs import Modal
from .theme import box, check, label

def conversion_dialog(app, source, name, commit):
    dialog = Modal(app, tr('画像をドット絵に変換'), name + "   |   " + f"{source.width} × {source.height} px")
    frames = box(dialog.content)
    frames.pack(fill="x")
    views = []
    for caption in (tr('元画像'), tr('変換結果')):
        panel = box(frames)
        panel.pack(side="left", padx=4)
        label(panel, caption, size=9, fg=t.MUTED).pack(anchor="w", pady=(0, 4))
        view = tk.Canvas(panel, width=282, height=174, bg=t.STAGE, bd=0,
                         highlightthickness=1, highlightbackground=t.BORDER)
        view.pack()
        views.append(view)

    controls = box(dialog.content)
    controls.pack(fill="x", padx=4, pady=(9, 0))
    block = tk.IntVar(value=3)
    detail = tk.IntVar(value=35)
    dither = tk.BooleanVar(value=False)
    fit = tk.StringVar(value=tr('全体を収める'))
    new_layer = tk.BooleanVar(value=True)
    for row, (caption, variable, low, high) in enumerate((
        (tr('モザイクの粗さ'), block, 1, 32),
        (tr('輪郭の復元'), detail, 0, 100),
    )):
        label(controls, caption, fg=t.MUTED, size=9).grid(row=row, column=0, sticky="w", padx=(0,12))
        field = tk.Scale(controls, from_=low, to=high, orient="horizontal", variable=variable, length=295, bd=0,
                         highlightthickness=1, highlightbackground=t.PANEL, highlightcolor=t.ACCENT,
                         bg=t.PANEL, fg=t.INK, activebackground=t.ACCENT, troughcolor=t.RAISED)
        field.grid(row=row, column=1, sticky="ew")
    controls.columnconfigure(1, weight=1)
    options = box(dialog.content)
    options.pack(fill="x", padx=4)
    menu = tk.OptionMenu(options, fit, tr('全体を収める'), tr('中央を切り抜く'))
    menu.configure(bg=t.RAISED, fg=t.INK, activebackground=t.SELECTED, activeforeground=t.INK, bd=0,
                   highlightthickness=1, highlightbackground=t.BORDER, highlightcolor=t.ACCENT)
    menu["menu"].configure(bg=t.PANEL, fg=t.INK)
    menu.pack(side="left", padx=(0,8))
    check(options, tr('色をディザリング'), dither).pack(side="left", padx=(0,8))
    layer_checkbox = check(options, tr('新しいレイヤーに配置'), new_layer)
    layer_checkbox.pack(side="left")
    if app.layer.kind != "pixel" or app.layer.locked:
        layer_checkbox.configure(state="disabled")

    pending = None
    view_image = None
    summary = label(dialog.content, "", fg=t.MUTED, size=9)
    summary.pack(anchor="w", padx=4, pady=(8,0))

    def draw(view, image, pixels):
        usable_w, usable_h = 270, 162
        ratio = min(usable_w / image.width, usable_h / image.height)
        if pixels and ratio >= 1:
            ratio = int(ratio)
        size = tuple(max(1, round(value * ratio)) for value in image.size)
        thumb = image.resize(size, Image.Resampling.NEAREST if pixels else Image.Resampling.LANCZOS).convert("RGBA")
        photo = ImageTk.PhotoImage(thumb)
        x, y = (282-thumb.width)//2, (174-thumb.height)//2
        view.delete("all")
        view.create_rectangle(x,y,x+thumb.width,y+thumb.height,fill=t.CHECKER_A,outline="")
        for yy in range(y,y+thumb.height,8):
            for xx in range(x,x+thumb.width,8):
                if ((xx-x)//8+(yy-y)//8)%2:
                    view.create_rectangle(xx,yy,min(xx+8,x+thumb.width),min(yy+8,y+thumb.height),fill=t.CHECKER_B,outline="")
        view.create_image(x, y, image=photo, anchor="nw")
        view.image = photo

    def converted():
        return preview_pixelated(source, app.scene, block=block.get(), detail=detail.get(), dither=dither.get(),
                                 fit="contain" if fit.get()==tr('全体を収める') else "cover")

    def refresh():
        nonlocal pending, view_image
        pending = None
        view_image = converted()
        draw(views[1], view_image, True)
        summary.configure(text=tr('{0} × {1} px   /   共通パレット  {2} 色', view_image.width, view_image.height, len(app.scene.palette)))

    def schedule(*_):
        nonlocal pending
        if pending is not None:
            dialog.window.after_cancel(pending)
        pending = dialog.window.after(120, refresh)

    def apply():
        # Recompute from the current controls if the preview debounce is pending.
        image = converted() if pending is not None else view_image
        commit(image, new_layer.get())

    for control in (block, detail, dither, fit):
        control.trace_add("write", schedule)
    draw(views[0], source, False)
    refresh()
    dialog.accept(tr('変換して配置'), apply)
    dialog.wait()
