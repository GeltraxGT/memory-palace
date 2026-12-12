"""Slice C demo checks: files exist, self-contained, honestly labelled.

Stdlib only. These tests read the demo files as text; they do not run a
browser and must pass on the slice branch alone.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DEMO_FILES = [WEB / "index.html", WEB / "palace.js", WEB / "style.css"]
ROOT_INDEX = ROOT / "index.html"


def read(path):
    return path.read_text(encoding="utf-8")


class DemoFilesExistTest(unittest.TestCase):
    def test_web_files_exist_and_nonempty(self):
        for path in DEMO_FILES:
            with self.subTest(path=path.name):
                self.assertTrue(path.is_file(), f"missing {path}")
                self.assertGreater(path.stat().st_size, 0)

    def test_root_index_redirects_to_web(self):
        self.assertTrue(ROOT_INDEX.is_file())
        html = read(ROOT_INDEX)
        self.assertIn("web/", html)
        self.assertRegex(html, r'http-equiv="refresh"[^>]*url=web/')


class SelfContainedTest(unittest.TestCase):
    def test_no_external_urls_anywhere(self):
        for path in DEMO_FILES + [ROOT_INDEX]:
            with self.subTest(path=str(path.relative_to(ROOT))):
                text = read(path)
                self.assertNotRegex(text, r"https?://")
                self.assertNotRegex(text, r'(?:src|href)\s*=\s*["\']//')
                self.assertNotIn("@import", text)
                self.assertNotRegex(text, r"url\(\s*['\"]?https?:")

    def test_only_local_assets_referenced(self):
        html = read(WEB / "index.html")
        refs = re.findall(r'(?:src|href)\s*=\s*"([^"]+)"', html)
        # data:, is the inline empty favicon; everything else is local.
        self.assertEqual(sorted(refs), ["data:,", "palace.js", "style.css"])


class HonestLabellingTest(unittest.TestCase):
    def test_simulation_label_present(self):
        html = read(WEB / "index.html")
        self.assertIn("In-browser simulation", html)
        self.assertIn("not the", html)
        self.assertIn("Python library", html)

    def test_core_rules_stated(self):
        html = read(WEB / "index.html")
        self.assertIn("0.7", html)          # distance falloff
        self.assertIn("100-tick half-life", html)
        self.assertIn("0.05", html)         # forget threshold
        js = read(WEB / "palace.js")
        self.assertIn("Math.pow(0.7", js)
        self.assertIn("HALF_LIFE = 100", js)
        self.assertIn("FORGET_THRESHOLD = 0.05", js)

    def test_loading_state_present_and_first(self):
        html = read(WEB / "index.html")
        self.assertIn('id="loading"', html)
        self.assertIn("Opening the palace", html)
        # Loading markup comes before the app markup in the document.
        self.assertLess(html.index('id="loading"'), html.index('id="app"'))
        # App starts hidden; palace.js reveals it.
        self.assertRegex(html, r'id="app"[^>]*hidden')


class AccessibilityTest(unittest.TestCase):
    def test_reduced_motion_respected(self):
        self.assertIn("prefers-reduced-motion", read(WEB / "style.css"))
        self.assertIn("prefers-reduced-motion", read(WEB / "palace.js"))

    def test_status_in_words_and_live_region(self):
        html = read(WEB / "index.html")
        self.assertIn('aria-live="polite"', html)
        js = read(WEB / "palace.js")
        for word in ("strong", "fading", "forgotten", "visited"):
            self.assertIn(word, js.lower())

    def test_keyboard_support_hooks(self):
        html = read(WEB / "index.html")
        self.assertIn("<kbd>/</kbd>", html)
        js = read(WEB / "palace.js")
        self.assertIn('"Enter"', js)
        self.assertIn("ArrowDown", js)


if __name__ == "__main__":
    unittest.main()
