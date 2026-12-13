"""Windows için tek dosyalık exe üretir: dist/Ceviriyorum.exe

    venv\\Scripts\\pip install pyinstaller
    venv\\Scripts\\python derle.py

NVIDIA kütüphaneleri ve modeller pakete girmez; program ilk açılışta indirir.
"""
from pathlib import Path

import PyInstaller.__main__

kok = Path(__file__).resolve().parent

secenekler = [
    str(kok / "ceviriyorum.py"), "--noconfirm", "--clean", "--windowed", "--onefile",
    "--name", "Ceviriyorum", "--icon", str(kok / "simge.ico"),
    "--add-data", f"{kok / 'fontlar'};fontlar",
    "--add-data", f"{kok / 'simge.ico'};.",
    "--collect-data", "faster_whisper",
    "--collect-binaries", "ctranslate2",
]
PyInstaller.__main__.run(secenekler)
