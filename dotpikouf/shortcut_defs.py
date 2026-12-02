"""Stable shortcut action IDs, defaults and Tk key parsing."""

KEYS = {
    "new":("Ctrl+N","New project","新規作品"), "open":("Ctrl+O","Open project","作品を開く"),
    "save":("Ctrl+S","Save","保存"), "save_as":("Ctrl+Shift+S","Save as","別名で保存"),
    "export":("Ctrl+E","Export","書き出し"), "import":("Ctrl+I","Import an image","画像を読み込む"),
    "undo":("Ctrl+Z","Undo","取り消し"), "redo":("Ctrl+Y","Redo","やり直し"),
    "copy":("Ctrl+C","Copy layer pixels","レイヤー内の絵をコピー"), "copy_merged":("Ctrl+Shift+C","Copy merged","合成画像をコピー"),
    "cut":("Ctrl+X","Cut","切り取り"), "paste":("Ctrl+V","Paste","貼り付け"),
    "paste_layer":("Ctrl+Shift+V","Paste as a new layer","新規レイヤーに貼り付け"),
    "select_all":("Ctrl+A","Select all","すべて選択"), "clear_selection":("Ctrl+D","Deselect","選択を解除"),
    "duplicate":("Ctrl+J","Duplicate layer","レイヤーを複製"), "clear":("Delete","Clear pixels","画素を消去"),
    "pencil":("B","Pen","ペン"), "erase":("E","Eraser","消しゴム"), "fill":("F","Fill","塗りつぶし"),
    "line":("L","Line","直線"), "pick":("I","Eyedropper","スポイト"), "select":("M","Select region","範囲選択"),
    "play":("Space","Play / pause","再生・停止"), "previous":("Left","Previous frame","前のコマ"),
    "next":("Right","Next frame","次のコマ"), "first":("Home","First frame","最初のコマ"),
    "last":("End","Last frame","最後のコマ"), "grid":("G","Toggle grid","グリッドを切り替え"),
    "fit":("0","Fit canvas","全体表示"), "zoom_out":("-","Zoom out","縮小"), "zoom_in":("+","Zoom in","拡大"),
    "preferences":("Ctrl+,","Settings","設定"), "shortcuts":("F1","Shortcut settings","ショートカット設定"),
}
DEFAULT_SHORTCUTS = {key:fields[0] for key,fields in KEYS.items()}
SPECIAL = {"space":"Space","left":"Left","right":"Right","up":"Up","down":"Down",
           "home":"Home","end":"End","delete":"Delete","pageup":"PageUp","pagedown":"PageDown",
           "enter":"Enter","insert":"Insert","backspace":"Backspace","-":"-","plus":"+",
           ",":",",".":".",**{f"f{i}":f"F{i}" for i in range(1,13)}}
TK_NAMES = {"Space":"space","PageUp":"Prior","PageDown":"Next","Enter":"Return",
            "Backspace":"BackSpace","-":"minus","+":"plus",",":"comma",".":"period"}
EVENT_NAMES = {value:key for key,value in TK_NAMES.items()}
EVENT_NAMES.update({"KP_Add":"+", "KP_Subtract":"-", "KP_Enter":"Enter",
                    **{f"KP_{i}":str(i) for i in range(10)}})
# X key state masks used by Tk on Windows. Num Lock and Caps Lock are independent.
MODIFIERS = (("Ctrl", 0x0004), ("Alt", 0x20000), ("Shift", 0x0001))


def normalize(value):
    if not isinstance(value,str):
        raise ValueError("Use a shortcut such as Ctrl+Shift+E.")
    if not value.strip():
        return ""
    raw = value.strip().lower()
    raw = "+".join(part.strip() for part in raw.split("+"))
    if raw.endswith("++") or raw=="+":
        raw = raw[:-1]+"plus"
    parts = [part.strip() for part in raw.split("+")]
    mods = parts[:-1]
    if len(mods)!=len(set(mods)) or any(mod not in ("ctrl","shift","alt") for mod in mods):
        raise ValueError("Use Ctrl, Shift or Alt followed by a key.")
    key = parts[-1]
    if len(key)==1 and key in "abcdefghijklmnopqrstuvwxyz0123456789":
        result = key.upper()
    elif key in SPECIAL:
        result = SPECIAL[key]
    else:
        raise ValueError("That key is not available for shortcuts.")
    return "+".join([mod.title() for mod in ("ctrl","alt","shift") if mod in mods]+[result])


def keymap(values):
    return {action:normalize(values.get(action,default)) for action, default in DEFAULT_SHORTCUTS.items()}


def conflicts(values):
    result={}
    for action,key in values.items():
        if key:
            result.setdefault(key,[]).append(action)
    return {key:actions for key,actions in result.items() if len(actions)>1}


def sequence(shortcut):
    shortcut = normalize(shortcut)
    if not shortcut:
        return None
    parts = shortcut.replace("++","+plus").split("+") if shortcut!="+" else ["plus"]
    modifiers = ["Control" if part=="Ctrl" else part for part in parts[:-1]]
    tail = parts[-1]
    if len(tail)==1 and tail.isalpha():
        tail = tail.upper() if "Shift" in modifiers else tail.lower()
    tail = TK_NAMES.get(tail,"plus" if tail=="plus" else tail)
    return "<"+"-".join([*modifiers,"KeyPress",tail])+">"


def event_shortcuts(keysym, state):
    """Yield the exact chord, then a symbol chord when Shift produced the symbol."""
    key = EVENT_NAMES.get(keysym, keysym.upper() if len(keysym)==1 else keysym)
    mods = [name for name, mask in MODIFIERS if state & mask]
    yield "+".join([*mods,key])
    if "Shift" in mods and key=="+" and keysym!="KP_Add":
        yield "+".join([*(mod for mod in mods if mod!="Shift"),key])
