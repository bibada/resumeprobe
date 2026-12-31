import hashlib
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from scripts.bundle import PAGES, package
from resumeprobe import __version__


class BundleTest(unittest.TestCase):
    def test_only_demo_and_wheel_are_distributed(self):
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)
            site = dist / "site-full"
            site.mkdir()
            for page in PAGES:
                (site / (page + ".html")).write_text(page)
            with ZipFile(dist / f"resumeprobe-{__version__}-py3-none-any.whl", "w") as wheel:
                wheel.writestr("resumeprobe/batch.py", "")
            package(dist)
            assets = dist / "assets"
            sums = (assets / "SHA256SUMS.txt").read_text().splitlines()
            self.assertEqual(len(sums), 2)
            for line in sums:
                checksum, name = line.split()
                self.assertEqual(checksum, hashlib.sha256((assets / name).read_bytes()).hexdigest())
            with ZipFile(next(assets.glob("*.zip"))) as archive:
                self.assertEqual(archive.namelist(), [page + ".html" for page in PAGES])
            (site / "batch.sqlite").touch()
            with self.assertRaises(ValueError):
                package(dist)
            (site / "batch.sqlite").unlink()
            (site / "native.html").unlink()
            with self.assertRaises(ValueError):
                package(dist)
