# -*- mode: python ; coding: utf-8 -*-
# PyInstaller-Bauplan. Aufruf über build-release.ps1 (erzeugt vorher Versionsangaben und Build-Commit).
# Onedir, damit die Qt-Bibliotheken austauschbar bleiben (LGPL-3.0).

import os

datas = [("netmonitor/assets", "netmonitor/assets")]
if os.path.exists("build/build-commit.txt"):  # für die Erkennung neu gebauter Releases (portabel)
    datas.append(("build/build-commit.txt", "netmonitor"))

a = Analysis(
    ["netmonitor.pyw"],
    pathex=["."],
    datas=datas,
    excludes=["tkinter", "unittest", "pydoc", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtOpenGL"],
    noarchive=False,
)
# Software-OpenGL braucht eine reine Widgets-App nicht; von den Qt-Übersetzungen nur die deutsche
# Grundausstattung (Kontextmenüs, Standardschaltflächen). Spart rund 25 MB.
a.binaries = [entry for entry in a.binaries if not entry[0].endswith("opengl32sw.dll")]
a.datas = [entry for entry in a.datas if "translations" not in entry[0].replace("\\", "/").split("/")
           or entry[0].endswith("qtbase_de.qm")]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="NetMonitor",
    console=False,
    upx=False,
    icon="netmonitor/assets/app.ico",
    version="build/version-info.txt",
)
COLLECT(exe, a.binaries, a.datas, name="NetMonitor", upx=False)
