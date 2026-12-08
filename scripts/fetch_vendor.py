"""Download the tools the packaged app ships with, into build/vendor/ (for applybot.spec).

    uv run python scripts/fetch_vendor.py

- vendor/tectonic/tectonic.exe   Tectonic, pinned to the version the Dockerfile uses, with
                                 its published SHA-256 checked before it's unpacked.
- vendor/tectonic-cache/         The LaTeX packages a CV needs. Tectonic downloads packages
                                 the first time a document uses them, so compiling the
                                 sample CV once fills the cache; shipped, it lets the app
                                 compile offline from the first run.
- vendor/fastembed/              The embedding model the CV search uses.

Run it again to start over; it replaces build/vendor/.
"""

import hashlib
import io
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

import httpx

from applybot.latex.compiler import compile_tex
from applybot.tools.cv_index import FastEmbedder

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "build" / "vendor"
SAMPLE = ROOT / "tests" / "fixtures" / "sample_cv.tex"

TECTONIC_VERSION = "0.17.0"  # keep in step with the Dockerfile
TECTONIC_ZIP = f"tectonic-{TECTONIC_VERSION}-x86_64-pc-windows-msvc.zip"
TECTONIC_URL = (
    "https://github.com/tectonic-typesetting/tectonic/releases/download/"
    f"tectonic%40{TECTONIC_VERSION}/{TECTONIC_ZIP}"
)
# From the release page; a different file (corrupted, or swapped) is refused.
TECTONIC_SHA256 = "f61ce51f0b0ade1015b7de7ef368541c5424e9756ecbd0d7af97d6d48030845f"


def fetch_tectonic(folder: Path) -> Path:
    print(f"Downloading {TECTONIC_ZIP}...")
    response = httpx.get(TECTONIC_URL, follow_redirects=True, timeout=120)
    response.raise_for_status()
    digest = hashlib.sha256(response.content).hexdigest()
    if digest != TECTONIC_SHA256:
        raise SystemExit(f"{TECTONIC_ZIP} has SHA-256 {digest}, expected {TECTONIC_SHA256}.")
    folder.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        archive.extract("tectonic.exe", folder)
    return folder / "tectonic.exe"


def fill_tex_cache(tectonic: Path, cache: Path) -> None:
    print("Compiling the sample CV to download its LaTeX packages...")
    # compile_tex finds Tectonic on PATH from the repo, so put the downloaded one first,
    # and send its packages into the cache folder that will be shipped.
    os.environ["PATH"] = f"{tectonic.parent}{os.pathsep}{os.environ['PATH']}"
    os.environ["TECTONIC_CACHE_DIR"] = str(cache)
    with tempfile.TemporaryDirectory() as tmp:
        tex = Path(tmp) / "sample_cv.tex"
        shutil.copy(SAMPLE, tex)
        result = compile_tex(tex)
    if not result.success:
        raise SystemExit("The sample CV didn't compile:\n" + result.log[-2000:])


def fetch_model(cache: Path) -> None:
    print("Downloading the embedding model...")
    FastEmbedder(cache_dir=cache).embed_query("deployment pipelines")


def size(folder: Path) -> str:
    total = sum(file.stat().st_size for file in folder.rglob("*") if file.is_file())
    return f"{total / 1e6:.0f} MB"


def main() -> None:
    shutil.rmtree(VENDOR, ignore_errors=True)
    tectonic = fetch_tectonic(VENDOR / "tectonic")
    fill_tex_cache(tectonic, VENDOR / "tectonic-cache")
    fetch_model(VENDOR / "fastembed")
    for part in ["tectonic", "tectonic-cache", "fastembed"]:
        print(f"  {part}: {size(VENDOR / part)}")
    print(f"Done: {VENDOR}")


if __name__ == "__main__":
    main()
