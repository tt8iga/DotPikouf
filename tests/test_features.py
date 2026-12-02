"""Regressions for the user-visible editing and automation additions."""

import base64
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from dotpikouf.commands import History
from dotpikouf.convert import pixelate, quantized_rgba
from dotpikouf.mcp import execute, tool_reply
from dotpikouf.model import blank, from_doc, to_doc
from dotpikouf.render import layer_image, layer_pose, render, transform
from dotpikouf import settings


class EditingTests(unittest.TestCase):
    def make_project(self):
        history = History(blank(width=16, height=16, frames=12))
        layer = history.scene.layers[0].id
        self.emplace(history, layer)
        return history, layer

    def emplace(self, history, layer):
        history.apply([{"op":"pixel.paint","layer":layer,"frame":0,"color":7,"points":[[2,3]]}])

    def test_copy_raw_vs_transformed_and_paste_uses_common_history(self):
        history, layer = self.make_project()
        history.apply([{"op":"layer.set","layer":layer,"values":{"scale_x":200,"scale_y":150,"x":2,"y":1}}])
        scene = history.scene
        self.assertEqual(layer_image(scene, scene.layer(layer), 0).getpixel((2,3)), 7)
        self.assertEqual(render(scene,0).getpixel((6,6)), 7)
        self.assertEqual(render(scene,0).getpixel((2,3)), 0)
        pose = layer_pose(scene,scene.layer(layer),0)
        for y in range(1,16):
            local = pose.local(6,y,16,16,False)
            self.assertEqual(layer_image(scene,scene.layer(layer),0).getpixel(local),render(scene,0).getpixel((6,y)))
        history.apply([{"op":"pixel.paste","layer":layer,"frame":0,"x":3,"y":5,"width":2,"height":1,"pixels":[[9,1],[0,1]]}])
        self.assertEqual(history.scene.layer(layer).cels[0][5*16+3], 9)
        history.step()
        self.assertEqual(history.scene.layer(layer).cels[0][5*16+3], 0)

    def test_duplicate_all_frames_and_transparency_after_cut(self):
        history, layer = self.make_project()
        history.apply([{"op":"key.set","layer":layer,"frame":5,"values":{"scale_x":200}}])
        duplicate = history.apply([{"op":"layer.duplicate","layer":layer}])["results"][0]
        self.assertEqual(history.scene.layer(duplicate).keys, history.scene.layer(layer).keys)
        history.apply([{"op":"pixel.paste","layer":duplicate,"frame":0,"x":2,"y":3,
                        "width":1,"height":1,"pixels":[[0,1]],"keep_under_transparency":False}])
        self.assertEqual(history.scene.layer(duplicate).cels[0][3*16+2], 0)
        self.assertEqual(history.scene.layer(layer).cels[0][3*16+2], 7)

    def test_effects_non_destructive_and_scale_keyframes_loop(self):
        history, layer = self.make_project()
        original = history.scene.layer(layer).cels[0]
        before = render(history.scene,0)
        history.apply([
            {"op":"layer.effect","layer":layer,"effect":"motion","values":{"enabled":True,"follow_keys":False,"x":3,"strength":100}},
            {"op":"layer.effect","layer":layer,"effect":"color","values":{"mode":"tint","color":4,"strength":100}}
        ])
        scene = history.scene
        result = render(scene,0)
        self.assertEqual(result.getpixel((2,3)), 4)
        self.assertGreater(sum(value == 4 for value in result.tobytes()), 1)
        self.assertEqual(before.getpixel((2,3)), 7)
        self.assertIs(scene.layer(layer).cels[0], original)
        history.apply([{"op":"key.set","layer":layer,"frame":0,"values":{"scale_x":100}},
                       {"op":"key.set","layer":layer,"frame":6,"values":{"scale_x":200}}])
        scene = history.scene
        self.assertEqual(transform(scene,scene.layer(layer),9)["scale_x"],150)
        self.assertEqual(render(scene,0).tobytes(),render(scene,12).tobytes())
        self.assertEqual(from_doc(to_doc(scene)), scene)

    def test_background_is_palette_index_and_undoable(self):
        history, _ = self.make_project()
        history.apply([{"op":"scene.set","values":{"background":2}}])
        self.assertEqual(render(history.scene,0).getpixel((0,0)),2)
        history.step()
        self.assertEqual(render(history.scene,0).getpixel((0,0)),0)


class ConversionAndSettingsTests(unittest.TestCase):
    def test_retains_project_palette_and_alpha_from_import(self):
        scene = blank(width=17,height=19)
        source = Image.new("RGBA",(3,75))
        source.paste((255,225,172,255),(0,0,3,40))
        for fit in ("contain","cover"):
            result = pixelate(source,scene,block=32,detail=55,dither=True,fit=fit)
            self.assertEqual(result.size,(17,19))
            self.assertLessEqual(max(result.tobytes()),len(scene.palette))
        pair = Image.new("RGBA",(2,1))
        pair.putpixel((1,0),(255,225,172,255))
        self.assertEqual(quantized_rgba(pair,scene).tobytes(), bytes([0,9]))

    def test_app_preferences_are_versioned_json(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"DOTPIKOUF_DATA_DIR":directory}):
            settings.save({**settings.DEFAULTS,"theme":"light","new_fps":20,"new_frames":32})
            file = Path(directory) / "settings.json"
            self.assertEqual(json.loads(file.read_text("utf-8"))["theme"],"light")
            self.assertEqual(settings.load()["new_fps"],20)
            file.write_text('{"version":1,"theme":"unknown","new_height":900}',"utf-8")
            self.assertEqual(settings.load()["new_height"],settings.DEFAULTS["new_height"])


class ImagesForMcpTests(unittest.TestCase):
    def test_image_is_a_native_png_block_with_coordinates(self):
        history = History(blank(width=16,height=16))
        layer = history.scene.layers[0].id
        history.apply([{"op":"pixel.paint","layer":layer,"frame":0,"color":9,"points":[[3,2]]}])
        result = tool_reply("image_view",{"target":"layer","layer":layer,"region":{"x":2,"y":2,"width":3,"height":3},"scale":2},
                            lambda name,args: execute(history,0,layer,name,args))
        image = result["content"][0]
        self.assertEqual((image["type"],image["mimeType"]),("image","image/png"))
        with Image.open(BytesIO(base64.b64decode(image["data"]))) as png:
            self.assertEqual(png.size,(6,6))
            self.assertEqual(png.getpixel((2,0)),9)
        self.assertEqual(result["structuredContent"]["layer"],layer)
        self.assertNotIn("image_png",result["structuredContent"])

    def test_reference_only_when_selected(self):
        history = History(blank(width=16,height=16))
        layer = history.scene.layers[0].id
        with self.assertRaises(ValueError):
            execute(history,0,layer,"image_view",{"target":"reference"})
        reference = ("example.png",Image.new("RGBA",(1200,800)))
        data = execute(history,0,layer,"image_view",{"target":"reference"},reference)
        self.assertEqual(data["image_width"],768)
        self.assertEqual(data["name"],"example.png")


if __name__ == "__main__":
    unittest.main()
