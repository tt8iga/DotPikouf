"""Public compatibility and trust-regression tests for plug-in API 1.0."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from dotpikouf import settings
from dotpikouf.i18n import set_language
from dotpikouf.mcp import public_contract
from dotpikouf.model import blank
from dotpikouf.plugin_actions import codec, effect
from dotpikouf.plugins import API_VERSION, PluginRegistry
from dotpikouf.render import put_indexed
from dotpikouf.sample import sample_scene
from dotpikouf.shortcut_defs import normalize, sequence


ROOT = Path(__file__).resolve().parents[1]


class PluginRegistryTests(unittest.TestCase):
    def setUp(self):
        self.storage = tempfile.TemporaryDirectory()
        self.addCleanup(self.storage.cleanup)
        self.home = Path(self.storage.name)
        self.registry = PluginRegistry(self.home)
        self.base = {"api_version":"1.0", "version":"1.0.0", "id":"org.example.mirror",
                     "name":"Mirror", "publisher":"Example", "kind":"effect", "runtime":"recipe",
                     "steps":[{"op":"flip_x"}]}

    def pack(self,data,worker=None):
        target=self.home/"package.zip"
        with ZipFile(target,"w") as bundle:
            bundle.writestr("plugin.json",json.dumps(data))
            if worker:
                bundle.writestr("worker.exe",worker)
        return target

    def enable(self, data):
        entry=self.registry.install(self.pack(data))
        self.registry.trust(entry.id,entry.digest)
        self.registry.set_enabled(entry.id,True)
        return self.registry.get(entry.id)

    def test_install_review_disable_and_edit_are_separate(self):
        scene=blank(width=16,height=16)
        image=Image.new("P",(16,16))
        image.putpixel((3,4),9)
        image=put_indexed(image,scene)
        entry=self.registry.install(self.pack(self.base))
        self.assertFalse(entry.trusted or entry.enabled)
        with self.assertRaises(ValueError):
            self.registry.set_enabled(entry.id,True)
        with self.assertRaises(RuntimeError):
            effect(entry,image,scene)
        self.registry.trust(entry.id,entry.digest)
        self.assertFalse(self.registry.get(entry.id).enabled)
        self.registry.set_enabled(entry.id,True)
        enabled=self.registry.get(entry.id)
        output=effect(enabled,image,scene)
        self.assertEqual(output[4*16+12],9)
        self.assertEqual(image.getpixel((3,4)),9)
        self.registry.revoke(entry.id)
        self.assertEqual(self.registry.available("effect"),[])

    def test_package_update_changes_fingerprint_and_requires_fresh_approval(self):
        old=self.enable(self.base)
        new=self.registry.install(self.pack({**self.base,"version":"1.1.0"}))
        self.assertNotEqual(old.digest,new.digest)
        self.assertFalse(new.trusted or new.enabled)
        with self.assertRaises(ValueError):
            self.registry.trust(new.id,old.digest)

    def test_api_version_rejects_incompatible_and_unexpected_members(self):
        with self.assertRaisesRegex(ValueError,"Unsupported plug-in API"):
            self.registry.install(self.pack({**self.base,"api_version":"2.0"}))
        path=self.pack(self.base)
        with ZipFile(path,"a") as zip_:
            zip_.writestr("assets/extra.txt","x")
        with self.assertRaises(ValueError):
            self.registry.install(path)

    def test_native_bytes_rechecked_before_launch(self):
        native={**self.base,"runtime":"native"}
        entry=self.registry.install(self.pack(native,b"MZ fixture there is no execution in this test"))
        self.registry.trust(entry.id,entry.digest)
        self.registry.set_enabled(entry.id,True)
        entry=self.registry.get(entry.id)
        (entry.location/"worker.exe").write_bytes(b"MZ modified")
        with self.assertRaisesRegex(ValueError,"files changed"):
            entry.worker_bytes()

    def test_native_approval_is_rechecked_in_the_background_job(self):
        native={**self.base,"runtime":"native"}
        entry=self.registry.install(self.pack(native,b"MZ placeholder"))
        self.registry.trust(entry.id,entry.digest)
        self.registry.set_enabled(entry.id,True)
        formerly_enabled=self.registry.get(entry.id)
        self.registry.revoke(entry.id)
        scene=blank(width=16,height=16)
        with patch("dotpikouf.plugin_actions.run_worker") as run:
            with self.assertRaisesRegex(ValueError,"before launch"):
                effect(formerly_enabled,Image.new("RGBA",(16,16)),scene)
            run.assert_not_called()

    def test_fault_disables_only_that_package(self):
        active=self.enable(self.base)
        another=self.enable({**self.base,"id":"org.example.other"})
        self.registry.failed(active,"Unknown exit")
        disabled=self.registry.get(active.id)
        self.assertFalse(disabled.enabled)
        self.assertTrue(disabled.trusted)
        self.assertEqual(disabled.last_error,"Unknown exit")
        self.assertTrue(self.registry.get(another.id).enabled)

    def test_builtin_codec_and_layout_do_not_need_a_worker(self):
        active=self.enable({**self.base,"kind":"codec","runtime":"builtin","extension":"png","format":"png"})
        target=self.home/"test.png"
        codec(active,blank(width=16,height=19),target,1,0,lambda *_:None)
        with Image.open(target) as image:
            self.assertEqual(image.size,(16,19))
        layout={**self.base,"id":"org.example.layout","kind":"layout","runtime":"layout",
                "layout":{"tools":"right","inspector":"left","timeline":"top"}}
        preset=self.enable(layout)
        self.assertEqual(preset.manifest["layout"]["timeline"],"top")


class CompatibilityTests(unittest.TestCase):
    def test_migrates_old_json_and_preserves_language_layout_shortcuts(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{"DOTPIKOUF_DATA_DIR":directory}):
            file=Path(directory)/"settings.json"
            file.write_text('{"version":1,"new_fps":8,"theme":"light"}',"utf-8")
            prefs=settings.load()
            self.assertEqual((prefs["theme"],prefs["new_fps"],prefs["language"]),("light",8,"en"))
            self.assertEqual(prefs["layout"],settings.DEFAULT_LAYOUT)
            prefs["language"]="ja"
            prefs["layout"]["timeline"]="top"
            prefs["shortcuts"]["play"]="P"
            settings.save(prefs)
            result=settings.load()
            self.assertEqual((result["language"],result["layout"]["timeline"],result["shortcuts"]["play"]),("ja","top","P"))

    def test_sample_translates_at_creation_and_shortcuts_bind(self):
        self.addCleanup(set_language,"en")
        set_language("en")
        self.assertEqual(sample_scene().name,"Lantern by the Lake")
        set_language("ja")
        self.assertEqual(sample_scene().name,"湖畔の灯り")
        self.assertEqual(normalize(" shift + ctrl + e "),"Ctrl+Shift+E")
        self.assertEqual(sequence("Ctrl+Shift+E"),"<Control-Shift-KeyPress-E>")

    def test_mcp_public_contract_matches_runtime_and_plugin_version_is_independent(self):
        reference=json.loads((ROOT/"docs"/"schemas"/"mcp-tools-1.0.json").read_text("utf-8"))
        self.assertEqual(reference,public_contract())
        self.assertEqual(API_VERSION,"1.0")
        self.assertIn("scene_apply",[tool["name"] for tool in reference["tools"]])


if __name__=="__main__":
    unittest.main()
