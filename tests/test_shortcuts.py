"""Exercise real Tk key dispatch, including delayed Button class bindings."""

import os
import tempfile
import time
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from dotpikouf.shortcut_defs import DEFAULT_SHORTCUTS, sequence
from dotpikouf.ui import Editor


class ShortcutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        environment = patch.dict(os.environ, {"DOTPIKOUF_DATA_DIR": temp.name})
        environment.start()
        self.addCleanup(environment.stop)
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(self.root.destroy)
        with patch.object(Editor,"poll",lambda self: None):
            self.app = Editor(self.root)
        self.root.update()

    def key(self, widget, pattern, **kwargs):
        widget.focus_force()
        self.root.update()
        widget.event_generate(pattern, **kwargs)
        self.root.update()

    def wait(self, seconds=.18):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.root.update()
            time.sleep(.008)

    def test_space_toggles_once_and_advances_from_focused_play_button(self):
        app = self.app
        self.key(app.timeline.play, sequence("Space"))
        self.wait()
        self.assertTrue(app.playing)
        self.assertGreater(app.frame, 0)
        self.key(app.timeline.play, sequence("Space"))
        self.wait()
        self.assertFalse(app.playing)
        self.key(app.inspector.layer_list, sequence("Space"))
        self.assertTrue(app.playing)
        app.pause()

    def test_every_default_dispatches_exactly_its_command(self):
        app = self.app
        calls = []
        direct = {
            "new":"new", "open":"open", "export":"export_dialog", "import":"import_image",
            "cut":"cut_pixels", "duplicate":"duplicate", "clear":"clear_pixels",
            "play":"toggle_play", "grid":"toggle_grid", "preferences":"preferences_dialog", "shortcuts":"shortcuts",
        }
        for action, name in direct.items():
            setattr(app, name, lambda key=action: calls.append(key))
        app.save = lambda choose=False: calls.append("save_as" if choose else "save")
        app.undo = lambda redo=False: calls.append("redo" if redo else "undo")
        app.copy_pixels = lambda composite=False: calls.append("copy_merged" if composite else "copy")
        app.paste_pixels = lambda as_layer=False: calls.append("paste_layer" if as_layer else "paste")
        app.stage.select_all = lambda: calls.append("select_all")
        app.stage.clear_selection = lambda: calls.append("clear_selection")
        app.stage.reset_view = lambda: calls.append("fit")
        app.stage.change_zoom = lambda delta: calls.append("zoom_in" if delta>0 else "zoom_out")
        app.set_tool = calls.append
        app.frame = 8
        app.seek = lambda frame: calls.append({7:"previous",9:"next",0:"first",app.scene.frames-1:"last"}[frame])
        app.bindings()
        for action, shortcut in DEFAULT_SHORTCUTS.items():
            with self.subTest(shortcut=shortcut, action=action):
                calls.clear()
                self.key(app.stage, sequence(shortcut))
                self.assertEqual(calls, [action])
        for pattern, expected in (("<Control-Shift-KeyPress-Z>",["redo"]),
                                   ("<Control-KeyPress-b>",[]), ("<Shift-KeyPress-Left>",[])):
            calls.clear()
            self.key(app.stage, pattern)
            self.assertEqual(calls,expected)
        if self.root.tk.call("tk","windowingsystem")=="win32":
            for keycode,expected in ((107,"zoom_in"),(109,"zoom_out"),(96,"fit")):
                calls.clear()
                self.key(app.stage,"<KeyPress>",keycode=keycode,state=8)
                self.assertEqual(calls,[expected])

    def test_reassigned_disabled_and_typing(self):
        app = self.app
        app.preferences["shortcuts"]["play"] = "P"
        app.preferences["shortcuts"]["zoom_out"] = "Backspace"
        app.preferences["shortcuts"]["pencil"] = ""
        app.bindings()
        self.key(app.stage, sequence("Space"))
        self.assertFalse(app.playing)
        self.key(app.stage, sequence("P"), state=2)
        self.assertTrue(app.playing)
        app.pause()
        app.set_tool("erase")
        self.key(app.stage, sequence("B"))
        self.assertEqual(app.tool,"erase")
        app.stage.zoom = 4
        self.key(app.stage, sequence("Backspace"))
        self.assertEqual(app.stage.zoom,3)
        entry = ttk.Entry(app.workspace)
        entry.pack()
        app.bindings()
        self.key(entry, sequence("P"))
        self.assertEqual(entry.get(),"p")
        self.assertFalse(app.playing)
        app.stage.selection = (0,0,1,1)
        self.key(app.stage, "<KeyPress-Escape>")
        self.assertIsNone(app.stage.selection)
