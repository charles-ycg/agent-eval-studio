"""Build deterministic local artifacts from a clean checkout. No network or publication."""

import gzip
import hashlib
import io
import json
import os
import tarfile
import zipfile
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from setuptools import build_meta

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
EPOCH = 315532800  # Earliest DOS date supported by ZIP.


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(raw, version):
    """Drop generated packaging metadata from the developer ZIP only."""
    archive = OUT / raw.name
    source = OUT / f"agent-eval-studio-{version}-source.zip"
    with (
        tarfile.open(raw) as reader,
        archive.open("wb") as sink,
        gzip.GzipFile(filename="", mode="wb", fileobj=sink, mtime=EPOCH) as compressed,
        tarfile.open(mode="w", fileobj=compressed) as tar,
        zipfile.ZipFile(source, "w") as dev,
    ):
        for member in sorted(reader, key=lambda item: item.name):
            if member.isdir():
                continue
            if not member.isfile():
                raise ValueError(f"Expected regular file: {member.name}")
            path = PurePosixPath(member.name)
            rel = path.relative_to(path.parts[0])
            if path.is_absolute() or ".." in path.parts:
                raise ValueError("Invalid archive path")
            data = reader.extractfile(member).read()
            entry = tarfile.TarInfo(member.name)
            entry.mtime, entry.size = EPOCH, len(data)
            tar.addfile(entry, io.BytesIO(data))
            if rel.as_posix() in {"PKG-INFO", "setup.cfg"} or rel.parts[0].endswith(
                ".egg-info"
            ):
                continue
            if (ROOT / rel).read_bytes() != data:
                raise ValueError(f"Source mismatch: {rel}")
            item = zipfile.ZipInfo("agent-eval-studio/" + str(rel))
            item.external_attr = 0o100644 << 16
            dev.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED)
    return archive, source


def bill(wheel, meta):
    """CycloneDX inventory for the core wheel. Optional integrations ship separately."""
    for requirement in meta.get_all("Requires-Dist", []):
        if "extra ==" not in requirement:
            raise ValueError("Include new runtime dependencies in the inventory")
    name, version = meta["Name"], meta["Version"]
    ref = f"pkg:pypi/{name}@{version}"
    component = {
        "type": "library",
        "bom-ref": ref,
        "name": name,
        "version": version,
        "purl": ref,
        "licenses": [{"expression": meta["License-Expression"]}],
        "hashes": [{"alg": "SHA-256", "content": sha(wheel)}],
    }
    data = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {"component": component},
        "components": [],
        "dependencies": [{"ref": ref, "dependsOn": []}],
    }
    path = OUT / f"{name}-{version}.cdx.json"
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def main():
    os.chdir(ROOT)
    os.environ["SOURCE_DATE_EPOCH"] = str(EPOCH)
    OUT.mkdir(exist_ok=True)
    wheel = OUT / build_meta.build_wheel(str(OUT))
    with zipfile.ZipFile(wheel) as package:
        (metadata,) = (
            name for name in package.namelist() if name.endswith(".dist-info/METADATA")
        )
        meta = BytesParser().parsebytes(package.read(metadata))
        if meta["Name"] != "agent-eval-workbench":
            raise ValueError("Unexpected PyPI distribution name")
        description = (ROOT / "PYPI.md").read_text(encoding="utf-8").strip()
        if meta.get_payload(decode=True).decode("utf-8").strip() != description:
            raise ValueError("Wheel description differs from PYPI.md")
        for asset in (
            "index.html",
            "style.css",
            "logo.svg",
            "history.js",
            "app.js",
            "replay.js",
            "replay.css",
            "models.js",
            "models.css",
            "models.html",
            "shell.js",
            "home.js",
            "shell.css",
            "lab.js",
            "lab.css",
            "annotation.js",
            "annotation.css",
            "catalog.js",
            "catalog.css",
        ):
            package.getinfo("agent_eval/ui/" + asset)
        for asset in (
            "model_demo.json",
            "language_demo.json",
            "datasets/cli-regression.json",
            "datasets/creative-prompts.json",
        ):
            package.getinfo("agent_eval/" + asset)
        runtime = [
            name for name in package.namelist() if name.startswith("agent_eval/")
        ]
    with TemporaryDirectory() as tmp:
        raw = Path(tmp) / build_meta.build_sdist(tmp)
        archive, source = sources(raw, meta["Version"])
    # The developer ZIP is produced exclusively from the source distribution.
    with zipfile.ZipFile(source) as dev:
        for name in (
            *runtime,
            "README.md",
            "PYPI.md",
            "docs/cli-compare.md",
            "docs/playground.md",
            "docs/prompt-library.md",
            "docs/annotation.md",
            "docs/workbench.md",
            "examples/datasets/README.md",
            "examples/cli_compare.py",
            "integrations/opentelemetry/saved_review.json",
        ):
            dev.getinfo("agent-eval-studio/" + name)
    files = [archive, source, wheel, bill(wheel, meta)]
    checks = OUT / f"SHA256SUMS-{meta['Version']}.txt"
    checks.write_text("".join(f"{sha(p)}  {p.name}\n" for p in files), encoding="ascii")
    print(checks.read_text(encoding="ascii"))


if __name__ == "__main__":
    main()
