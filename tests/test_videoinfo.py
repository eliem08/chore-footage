"""Reading length, resolution and frame rate from real MP4/MOV files (made with ffmpeg; see fixtures)."""

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest

from chore_footage.__main__ import main
from chore_footage.videoinfo import VideoError, probe

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def fx(name):
    return os.path.join(FIX, name)


class ProbeTests(unittest.TestCase):
    def test_real_files(self):
        i = probe(fx("landscape-1080p30.mp4"))  # moov after the media, as cameras write it
        self.assertEqual((i.seconds, i.width, i.height, i.fps, i.resolution), (2.0, 1920, 1080, 30, "1080p"))
        i = probe(fx("portrait-720p60.mp4"))  # moov first (faststart), portrait
        self.assertEqual((i.seconds, i.width, i.height, i.fps, i.resolution), (1.5, 720, 1280, 60, "720p"))
        i = probe(fx("clip-2997.mov"))  # QuickTime, NTSC rate
        self.assertEqual((i.fps, i.fps_exact, i.resolution), (30, 29.97, "720p"))

    def test_unreadable_files(self):
        with self.assertRaisesRegex(VideoError, "not an MP4 or MOV"):
            probe(fx("clip.webm"))
        with tempfile.TemporaryDirectory() as tmp:
            cut = os.path.join(tmp, "cut.mp4")
            with open(fx("landscape-1080p30.mp4"), "rb") as src, open(cut, "wb") as dst:
                dst.write(src.read(20_000))  # a recording that stopped before its index was written
            with self.assertRaises(VideoError):
                probe(cut)


class SubmitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = os.path.join(self.tmp.name, "f.json")
        self.cli(
            "bounty-add",
            "fold",
            "--task",
            "fold laundry",
            "--pay-per-minute",
            "2",
            "--min-seconds",
            "1",
            "--min-resolution",
            "720p",
            "--min-fps",
            "30",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main([*argv, "--store", self.store])
        return code, out.getvalue()

    def submit(self, path, *extra):
        return self.cli(
            "submit", "ana", "fold", path, "--hands-visible", "0.9", "--lighting", "0.9", "--consent-signed", *extra
        )

    def test_file_wins_over_typed_values(self):
        code, out = self.submit(fx("landscape-1080p30.mp4"), "--seconds", "600", "--resolution", "4k", "--fps", "60")
        self.assertEqual(code, 0, out)
        self.assertIn("note: the file says 2s, 1080p, 30 fps; that is what counts", out)
        self.assertIn("read from the file: 2s, 1080p, 30 fps", out)
        rows = [json.loads(line) for line in self.cli("manifest")[1].splitlines() if line.startswith("{")]
        self.assertEqual((rows[0]["seconds"], rows[0]["specs"]), (2.0, "read from the file"))

    def test_unreadable_needs_declared_values_and_is_marked(self):
        webm = os.path.join(self.tmp.name, "c.webm")
        shutil.copy(fx("clip.webm"), webm)
        code, out = self.submit(webm)
        self.assertNotEqual(code, 0)
        code, out = self.submit(webm, "--seconds", "30", "--resolution", "720p", "--fps", "30")
        self.assertEqual(code, 0, out)
        self.assertIn("as declared (file not readable)", out)
        rows = [json.loads(line) for line in self.cli("manifest")[1].splitlines() if line.startswith("{")]
        self.assertEqual(rows[0]["specs"], "declared by the contributor")


if __name__ == "__main__":
    unittest.main()
