"""Plugin packaging manifests (Codex / DSH / QwenPaw) stay valid."""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


class CodexPlugin(unittest.TestCase):
    def test_plugin_manifest(self):
        plugin = load(".codex-plugin/plugin.json")
        self.assertEqual(plugin["name"], "triggercheck")
        self.assertTrue(plugin["version"])
        self.assertEqual(plugin["skills"], "./skills/")

    def test_marketplace(self):
        market = load(".agents/plugins/marketplace.json")
        self.assertEqual(market["name"], "triggercheck")
        entry = market["plugins"][0]
        self.assertEqual(entry["name"], "triggercheck")
        self.assertEqual(entry["source"], {"source": "local", "path": "./"})
        self.assertEqual(entry["policy"]["installation"], "AVAILABLE")

    def test_dsh_package(self):
        pkg = load("package.json")
        self.assertEqual(pkg["name"], "dsh-triggercheck")
        self.assertEqual(pkg["dsh"]["bundle"]["patch"], "./cordis.patch.yml")
        self.assertTrue((ROOT / "cordis.patch.yml").exists())
        self.assertTrue((ROOT / "index.js").exists())

    def test_qwenpaw_plugin(self):
        plugin = load("plugins/qwenpaw/plugin.json")
        self.assertEqual(plugin["id"], "triggercheck")
        self.assertEqual(plugin["entry"]["backend"], "main.py")
        self.assertIn("tools", plugin["sdk"]["capabilities"])
        self.assertTrue((ROOT / "plugins/qwenpaw/main.py").exists())

    def test_bundled_skill_and_scanner(self):
        skill = (ROOT / "skills/triggercheck/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: triggercheck", skill)
        self.assertTrue((ROOT / "triggercheck.py").exists())


if __name__ == "__main__":
    unittest.main()
