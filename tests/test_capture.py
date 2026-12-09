"""The capture page: one offline HTML file per bounty that records with the device camera and saves locally."""

import contextlib
import io
import os
import re
import tempfile
import unittest

from chore_footage.__main__ import main
from chore_footage.capture import page
from chore_footage.core import Bounty


class CapturePageTests(unittest.TestCase):
    def test_page_carries_the_bounty_and_makes_no_requests(self):
        b = Bounty("fold", "Fold <laundry>", 0.5, 60, 600, "egocentric", "1080p", 30)
        html = page(b)
        self.assertIn("Fold &lt;laundry&gt;", html)
        self.assertNotIn("Fold <laundry>", html)
        self.assertIn('"height": 1080', html)
        self.assertIn('"min": 60', html)
        self.assertIn("default-src 'none'", html)
        self.assertIsNone(re.search(r"(fetch|XMLHttpRequest|sendBeacon|WebSocket)\s*\(", html))
        self.assertLess(html.index('"video/mp4;codecs=avc1"'), html.index('"video/webm"'))  # MP4 preferred

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            store, out_file = os.path.join(tmp, "f.json"), os.path.join(tmp, "c.html")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                main(
                    ["bounty-add", "dust-shelf", "--task", "Dust a shelf", "--pay-per-minute", "0.4", "--store", store]
                )
                self.assertEqual(main(["capture-page", "dust-shelf", "--out", out_file, "--store", store]), 0)
                self.assertEqual(main(["capture-page", "nope", "--out", out_file, "--store", store]), 1)
            with open(out_file, encoding="utf-8") as fh:
                self.assertIn("Record: Dust a shelf", fh.read())


if __name__ == "__main__":
    unittest.main()
