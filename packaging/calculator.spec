# Builds one portable .exe. Run from the project folder:
#   .venv\Scripts\pyinstaller packaging\calculator.spec
from pathlib import Path

root = Path(SPECPATH).parent

a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    # numpy is only for the tests, and nothing here goes online (ssl, _hashlib). Together they add 12 MB.
    excludes=["numpy", "ssl", "_ssl", "_hashlib", "pytest", "_pytest", "pygments", "tkinter", "unittest", "pydoc"],
)
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    a.binaries,
    a.datas,
    name="Factorio Quality Calculator",
    icon=str(root / "packaging" / "icon.ico"),
    console=False,
    upx=False,
)
