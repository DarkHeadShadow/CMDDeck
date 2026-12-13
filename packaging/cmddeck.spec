# -*- mode: python ; coding: utf-8 -*-
"""Közös PyInstaller-leírás Windowsra és Linuxra (onedir: gyors indulás, nincs kibontás).

Futtatás a projekt gyökeréből:  pyinstaller --noconfirm packaging/cmddeck.spec
Előfeltétel: frontend/dist (npm run build) és dist/cmddeck-collector.pyz (cmddeck build-collector).
A csomag a _MEIPASS mappában ugyanazt a relatív szerkezetet kapja, mint a fejlesztői
projekt: catalog/, frontend/dist/, cmddeck/migrations/, collector/.
"""

import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 – a PyInstaller adja
for required in (ROOT / "frontend" / "dist" / "index.html", ROOT / "dist" / "cmddeck-collector.pyz"):
    if not required.is_file():
        raise SystemExit(f"Hiányzó build-előfeltétel: {required}")

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "backend")],
    datas=[
        (str(ROOT / "catalog"), "catalog"),
        (str(ROOT / "frontend" / "dist"), "frontend/dist"),
        (str(ROOT / "backend" / "cmddeck" / "migrations"), "cmddeck/migrations"),
        (str(ROOT / "dist" / "cmddeck-collector.pyz"), "collector"),
    ],
    # A uvicorn a protokoll- és ciklusmegvalósítást névből tölti be; ezeket
    # a statikus elemzés nem látja, ezért kifejezetten felvesszük őket.
    hiddenimports=[
        "uvicorn.logging", "uvicorn.loops.auto", "uvicorn.loops.asyncio",
        "uvicorn.protocols.http.auto", "uvicorn.protocols.http.h11_impl",
        "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on",
    ],
    excludes=["tkinter", "pytest", "IPython", "numpy"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="cmddeck",
    console=True,  # a konzolablak mutatja az URL-t; bezárása leállítja a szervert
    icon=str(ROOT / "packaging" / "windows" / "cmddeck.ico") if sys.platform == "win32" else None,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="cmddeck", upx=False)  # noqa: F821
