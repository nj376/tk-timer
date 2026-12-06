"""Régénère timekeeper/icon.icns et timekeeper/icon.png depuis docs/icon/icon.svg.

Usage (macOS, depuis la racine du projet) : .venv/bin/python docs/icon/build.py
Rendu natif (pas « offscreen ») pour que la police Menlo du texte soit trouvée.
"""
import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QRectF
from PySide6.QtGui import QGuiApplication, QImage, QPainter, Qt
from PySide6.QtSvg import QSvgRenderer

app = QGuiApplication([])
svg = QSvgRenderer("docs/icon/icon.svg")


def render(size: int, path: Path) -> None:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
    svg.render(p, QRectF(0, 0, size, size))
    p.end()
    img.save(str(path))


with tempfile.TemporaryDirectory() as tmp:
    iconset = Path(tmp) / "icon.iconset"
    iconset.mkdir()
    for s in (16, 32, 128, 256, 512):
        render(s, iconset / f"icon_{s}x{s}.png")
        render(s * 2, iconset / f"icon_{s}x{s}@2x.png")
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", "timekeeper/icon.icns"], check=True)
render(512, Path("timekeeper/icon.png"))
print("timekeeper/icon.icns et timekeeper/icon.png régénérés")
