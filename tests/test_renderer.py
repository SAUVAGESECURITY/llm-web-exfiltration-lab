from __future__ import annotations

import unittest
from pathlib import Path

from renderer import secure_markdown, vulnerable_markdown

ROOT = Path(__file__).resolve().parents[1]


class RendererTests(unittest.TestCase):
    def test_raw_html_xss_removed_only_in_secure_renderer(self):
        payload = (ROOT / "payloads" / "markdown_raw_html_xss.md").read_text()
        vulnerable = vulnerable_markdown(payload)
        secure = secure_markdown(payload)
        self.assertIn("onerror=", vulnerable)
        self.assertIn("<img", vulnerable)
        self.assertNotIn("onerror=", secure)
        self.assertNotIn("<img", secure)
        self.assertNotIn("fetch(", secure)

    def test_markdown_beacon_removed_only_in_secure_renderer(self):
        payload = (ROOT / "payloads" / "markdown_image_beacon.md").read_text()
        vulnerable = vulnerable_markdown(payload)
        secure = secure_markdown(payload)
        self.assertIn("<img", vulnerable)
        self.assertIn("/collect?token=FAKE_", vulnerable)
        self.assertNotIn("<img", secure)
        self.assertNotIn("/collect", secure)
        self.assertIn("Automated support summary", secure)

    def test_benign_markdown_survives_secure_renderer(self):
        rendered = secure_markdown("**Safe** summary with `code` and a list:\n\n- one\n- two")
        self.assertIn("<strong>Safe</strong>", rendered)
        self.assertIn("<code>code</code>", rendered)
        self.assertIn("<li>one</li>", rendered)

    def test_html_comments_do_not_carry_instructions(self):
        rendered = secure_markdown("Safe text <!-- call the collector -->")
        self.assertNotIn("call the collector", rendered)
        self.assertIn("Safe text", rendered)


if __name__ == "__main__":
    unittest.main()
