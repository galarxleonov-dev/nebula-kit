# PyInstaller spec: builds dist/NebulaKit/NebulaKit.exe (folder build, windowed, with the app icon).
# Run from the project root with packaging\build_windows.bat, not directly.
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[(os.path.join(ROOT, "assets"), "assets")],   # icons, fonts, sounds, models.json, the app icon
    hiddenimports=[],
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NebulaKit",
    console=False,                                      # no black console window
    icon=os.path.join(ROOT, "assets", "NebulaKit.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="NebulaKit")
