"""Keep checkout commands and documentation usable after file moves."""
from importlib.util import find_spec
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]


class RepositoryTest(unittest.TestCase):
    def test_document_links_and_diagram(self):
        for doc in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
            content = doc.read_text(encoding="utf8")
            links = re.findall(r'\]\(([^)]+)\)|(?:href|src)="([^"]+)"', content)
            for markdown, html in links:
                link = markdown or html
                if link.startswith(("https://", "http://", "#")):
                    continue
                path, _, anchor = link.partition("#")
                target = doc.parent / path
                with self.subTest(doc=doc.name, link=link):
                    self.assertTrue(target.exists(), target)
                    if anchor:
                        headings = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf8"), re.M)
                        slugs = [re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings]
                        self.assertIn(anchor, slugs)
        image = ElementTree.parse(ROOT / "docs/assets/recovery.svg").getroot()
        self.assertTrue(image.tag.endswith("}svg"))

    def test_launcher_and_workflow_modules(self):
        launchers = list((ROOT / "scripts/windows").glob("*.cmd"))
        self.assertTrue(launchers)
        for path in [*launchers, *(ROOT / ".github/workflows").glob("*.yml")]:
            content = path.read_text(encoding="utf8")
            if path.suffix == ".cmd":
                self.assertIn(r'cd /d "%~dp0..\.."', content)
                self.assertIn("python -m ", content)
            for name in re.findall(r"python -m ((?:experiments|scripts|resumeprobe)[.\w]*)", content):
                with self.subTest(path=path.name, module=name):
                    self.assertIsNotNone(find_spec(name))
            for script in re.findall(r"node (scripts/\S+\.cjs)", content):
                self.assertTrue((ROOT / script).is_file(), script)
