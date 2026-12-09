# PyInstaller spec: builds dist/ApplyBot/, a folder that runs ApplyBot without Python,
# Node or LaTeX installed.
#
#   uv sync --group package
#   cd frontend && npm run build && cd ..
#   uv run python scripts/fetch_vendor.py
#   uv run pyinstaller packaging/applybot.spec --noconfirm
#   dist\ApplyBot\applybot-cli.exe check
#
# A spec is Python that PyInstaller runs with its own names defined (Analysis, PYZ, EXE,
# COLLECT, SPECPATH). Analysis follows the imports from the entry script to find every
# module and DLL; `datas` adds the files that aren't imported (the built interface, the
# migration scripts Alembic reads from disk, and the bundled tools).
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent
VENDOR = ROOT / "build" / "vendor"
ICON = ROOT / "packaging" / "applybot.ico"  # from assets/icon.png by scripts/make_icon.py

# Fail early with a clear message rather than ship a folder that can't work.
for needed, how in [
    (ROOT / "frontend" / "dist" / "index.html", "run `npm run build` in frontend/"),
    (VENDOR / "tectonic" / "tectonic.exe", "run scripts/fetch_vendor.py"),
    (VENDOR / "tectonic-cache", "run scripts/fetch_vendor.py"),
    (VENDOR / "fastembed", "run scripts/fetch_vendor.py"),
    (ICON, "run scripts/make_icon.py"),
]:
    if not needed.exists():
        raise SystemExit(f"Missing {needed}: {how}.")

# (source, folder inside the package). The folders match bundle.py's constants.
datas = [
    (str(ROOT / "frontend" / "dist"), "frontend/dist"),
    (str(ROOT / "src" / "applybot" / "storage" / "migrations"), "applybot/storage/migrations"),
    (str(ROOT / "tests" / "fixtures" / "sample_cv.tex"), "tests/fixtures"),
    (str(VENDOR / "tectonic"), "vendor/tectonic"),
    (str(VENDOR / "tectonic-cache"), "vendor/tectonic-cache"),
    (str(VENDOR / "fastembed"), "vendor/fastembed"),
]
datas += collect_data_files("fastembed")
# Some libraries read their own version from their installed metadata at import time.
for package in ["fastembed", "langgraph", "anthropic", "keyring", "pywebview"]:
    datas += copy_metadata(package)

hiddenimports = [
    "keyring.backends.Windows",  # keyring picks its backend at run time, by name
    "webview.platforms.winforms",  # pywebview picks its window backend at run time
    "webview.platforms.edgechromium",
    "clr",
    *collect_submodules("uvicorn"),  # uvicorn loads its protocols and loops by name
]

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "src")],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "pytest", "IPython"],
)
pyz = PYZ(a.pure)

# Two programs from one analysis; entry.py tells them apart by name.
window_exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="ApplyBot",
    console=False,  # a window app: no console behind it
    icon=str(ICON),
    upx=False,
)
cli_exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="applybot-cli",
    console=True,
    icon=str(ICON),
    upx=False,
)
coll = COLLECT(window_exe, cli_exe, a.binaries, a.datas, name="ApplyBot", upx=False)
