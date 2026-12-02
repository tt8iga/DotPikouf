"""Regression tests for the shared history, scene compatibility and exporters."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from dotpikouf.commands import History
from dotpikouf.export import FORMATS, export
from dotpikouf.mcp import META_CLIENT_CAPS, META_VERSION, dispatch, execute
from dotpikouf.model import LEGACY_FORMAT, VERSION, blank, from_doc, read_scene, save_scene, to_doc
from dotpikouf.render import render, transform
from dotpikouf.sample import sample_scene
from dotpikouf.video import VIDEO_FORMATS, find_ffmpeg


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.history = History(blank(width=17, height=19))
        self.layer = self.history.scene.layers[0].id

    def mcp(self, name, args):
        return execute(self.history, 0, self.layer, name, args)

    def paint(self, x, color):
        return {"op": "pixel.paint", "frame": 0, "layer": self.layer, "points": [[x, 3]], "color": color}

    def test_mcp_batch_then_gui_undo_redo_and_stale_rejection(self):
        self.history.apply([self.paint(2, 1)])
        revision = self.history.revision
        result = self.mcp("scene_apply", {"revision": revision, "label": "二画素", "operations": [self.paint(5, 3), self.paint(6, 4)]})
        after = self.history.scene.layer(self.layer).cels[0]
        self.assertEqual([after[x+51] for x in (2,5,6)], [1,3,4])
        self.assertGreater(result["revision"], revision)
        with self.assertRaises(ValueError):
            self.mcp("scene_apply", {"revision": revision, "operations": [self.paint(0, 5)]})
        self.assertEqual(self.history.step()["source"], "MCP")
        undone = self.history.scene.layer(self.layer).cels[0]
        self.assertEqual([undone[x+51] for x in (2,5,6)], [1,0,0])
        self.assertEqual(self.history.step(redo=True)["label"], "二画素")
        self.assertEqual(self.history.scene.layer(self.layer).cels[0], after)

    def test_invalid_batch_does_not_change_revision_or_create_history(self):
        initial = self.history.scene
        with self.assertRaises(ValueError):
            self.mcp("scene_apply", {"revision": self.history.revision, "operations": [self.paint(5, 3), self.paint(17, 4)]})
        self.assertIs(self.history.scene, initial)
        self.assertEqual(self.history.back, [])

    def test_tile_updates_and_undo_use_shared_palette(self):
        history = self.history
        tile = history.apply([{"op":"tile.set","name":"緑","pixels":[4]*64}])["results"][0]
        layer = history.apply([{"op":"layer.add","name":"地面","kind":"tile"}])["results"][0]
        history.apply([{"op":"tile.paint","layer":layer,"points":[[1,1],[2,2]],"tile":tile}])
        self.assertEqual(render(history.scene, 0).getpixel((8,8)), 4)
        self.assertEqual(render(history.scene, 0).getpixel((16,18)), 4)
        history.apply([{"op":"tile.set","tile":tile,"name":"緑","pixels":[7]*64}])
        self.assertEqual(render(history.scene, 0).getpixel((8,8)), 7)
        history.step()
        self.assertEqual(render(history.scene, 0).getpixel((8,8)), 4)


class FormatTests(unittest.TestCase):
    def test_reopen_version_one_with_older_optional_fields_and_rle(self):
        scene = blank(width=16, height=16)
        doc = to_doc(scene)
        doc.update(format=LEGACY_FORMAT, version=1)
        doc.pop("background")
        doc.pop("camera")
        doc.pop("tile_size")
        doc["layers"][0].pop("parallax")
        doc["layers"][0].pop("scale_x")
        doc["layers"][0].pop("scale_y")
        doc["layers"][0].pop("effects")
        self.assertEqual(from_doc(doc), scene)
        doc["version"] = 999
        with self.assertRaises(ValueError):
            from_doc(doc)

    def test_roundtrip_and_seamless_timing(self):
        scene = sample_scene()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "loop.dotpikouf"
            save_scene(path, scene)
            self.assertEqual(read_scene(path), scene)
            self.assertEqual(json.loads(path.read_text("utf-8"))["version"], VERSION)
        self.assertEqual(render(scene, 0).tobytes(), render(scene, scene.frames).tobytes())
        self.assertNotEqual(render(scene, 0).tobytes(), render(scene, 7).tobytes())
        smoke = scene.layer("smoke")
        self.assertEqual(transform(scene, smoke, 42)["x"], 1)

    def test_image_formats_decode_with_expected_frame_count_and_alpha(self):
        scene = blank(width=17, height=19)
        scene.frames, scene.fps = 5, 19
        history = History(scene)
        for i in range(scene.frames):
            history.apply([{"op":"cel.set","layer":scene.layers[0].id,"frame":i,"mode":"blank"},
                           {"op":"pixel.paint","layer":scene.layers[0].id,"frame":i,"points":[[i,3]],"color":5}])
        scene = history.scene
        with tempfile.TemporaryDirectory() as directory:
            for kind in (kind for kind in FORMATS if kind not in VIDEO_FORMATS):
                with self.subTest(kind=kind):
                    path = Path(directory) / ("loop." + kind)
                    export(scene, path, kind, frame=2)
                    with Image.open(path) as still:
                        animated = kind != "png"
                        self.assertEqual(getattr(still,"n_frames",1), 5 if animated else 1)
                        if animated:
                            self.assertEqual(still.info["loop"], 0)
                            still.seek(2)
                        rgba = still.convert("RGBA")
                        self.assertEqual(rgba.getpixel((1,3))[3], 0)
                        self.assertEqual(rgba.getpixel((2,3))[3], 255)

    def test_missing_ffmpeg_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "loop.mp4"
            target.write_bytes(b"original")
            with patch.dict(os.environ, {"DOTPIKOUF_FFMPEG":str(target.parent/"missing.exe")}):
                with self.assertRaisesRegex(ValueError, "DOTPIKOUF_FFMPEG"):
                    export(blank(),target,"mp4")
            self.assertEqual(target.read_bytes(), b"original")
            self.assertEqual(list(target.parent.iterdir()), [target])

    def test_external_video_formats(self):
        try:
            ffmpeg = find_ffmpeg()
        except ValueError:
            if os.environ.get("DOTPIKOUF_FFMPEG"):
                raise
            self.skipTest("An external FFmpeg installation is needed for this check")
        scene = blank(width=17,height=19)
        scene.frames,scene.fps = 5,19
        with tempfile.TemporaryDirectory() as directory:
            for kind in VIDEO_FORMATS:
                with self.subTest(kind=kind):
                    target = Path(directory) / ("loop."+kind)
                    export(scene,target,kind)
                    decoded = subprocess.run(
                        [str(ffmpeg),"-hide_banner","-i",str(target),"-an","-vf","showinfo",
                         "-filter_threads","1","-c:v","rawvideo","-threads","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"],
                        capture_output=True,check=True,timeout=20)
                    w,h = (18,20) if kind=="mp4" else (17,19)
                    self.assertIn(f"s:{w}x{h}".encode(),decoded.stderr)
                    self.assertIn(b"frame_rate: 19/1",decoded.stderr)
                    self.assertEqual(len(decoded.stdout),w*h*3*scene.frames)


class ProtocolTests(unittest.TestCase):
    def test_legacy_and_modern_discovery(self):
        def req(method, params):
            return dispatch({"jsonrpc":"2.0","id":1,"method":method,"params":params})
        self.assertEqual(req("initialize",{"protocolVersion":"2025-11-25"})["result"]["protocolVersion"],"2025-11-25")
        modern = {"_meta": {META_VERSION:"2026-07-28", META_CLIENT_CAPS:{}}}
        self.assertIn("2026-07-28", req("server/discover",modern)["result"]["supportedVersions"])
        self.assertGreaterEqual(len(req("tools/list",modern)["result"]["tools"]), 6)


if __name__ == "__main__":
    unittest.main()
