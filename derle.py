"""Windows için taşınabilir exe üretir: dist/Ceviriyorum/ ve zip'i.

    venv\\Scripts\\pip install pyinstaller
    venv\\Scripts\\python derle.py
"""
import shutil
import sys
from pathlib import Path

import PyInstaller.__main__

kok = Path(__file__).resolve().parent
nvidia = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"

secenekler = [
    str(kok / "ceviriyorum.py"), "--noconfirm", "--clean", "--windowed",
    "--name", "Ceviriyorum", "--icon", str(kok / "simge.ico"),
    "--add-data", f"{kok / 'fontlar'};fontlar",
    "--add-data", f"{kok / 'simge.ico'};.",
    "--collect-data", "faster_whisper",
    "--collect-binaries", "ctranslate2",
]
for paket in ("cublas", "cudnn"):
    for dll in (nvidia / paket / "bin").glob("*.dll"):
        secenekler += ["--add-binary", f"{dll};nvidia/{paket}/bin"]

PyInstaller.__main__.run(secenekler)

cikti = kok / "dist" / "Ceviriyorum"
shutil.copy(kok / "OKUBENI.txt", cikti)
shutil.make_archive(str(kok / "dist" / "Ceviriyorum-windows-x64"), "zip", kok / "dist", "Ceviriyorum")
