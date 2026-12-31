"""Assemble only the tested wheel and explicitly selected offline reports."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from resumeprobe import __version__


PAGES = ("index", "crash", "native", "sequence", "retention", "batch", "policy", "delay", "risk")


def package(dist):
    prefix = f"resumeprobe-{__version__}"
    site = dist / "site-full"
    assets = dist / "assets"
    assets.mkdir(exist_ok=True)
    wheel = assets / f"{prefix}-py3-none-any.whl"
    demo = assets / f"{prefix}-demo.zip"
    sums = assets / "SHA256SUMS.txt"
    if set(assets.iterdir()) - {wheel, demo, sums}:
        raise ValueError("Unexpected files in release output")
    files = [site / (name + ".html") for name in PAGES]
    if set(site.iterdir()) != set(files) or any(p.is_symlink() or not p.is_file() for p in files):
        raise ValueError("Unexpected site contents")
    wheel.write_bytes((dist / wheel.name).read_bytes())
    with ZipFile(wheel) as archive:
        if archive.testzip() or "resumeprobe/batch.py" not in archive.namelist():
            raise ValueError("Invalid SDK wheel")
    with ZipFile(demo, "w", compression=ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.name)
    with ZipFile(demo) as archive:
        for path in files:
            if archive.read(path.name) != path.read_bytes():
                raise ValueError(path)
    sums.write_bytes("".join(f"{sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
                             for p in (demo, wheel)).encode("ascii"))


if __name__ == "__main__":
    package(Path("dist"))
