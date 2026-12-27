"""Makes docs/*.jpg from an invented disk, so no real file names end up in the repository.

python scripts/make_screenshots.py (needs Pillow)
"""
import io
import os
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["SPACEIT_CONFIG_DIR"] = tempfile.mkdtemp()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "1.25")
from PIL import Image  # noqa: E402
from PySide6.QtCore import QBuffer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from spaceit import i18n, theme  # noqa: E402
from spaceit.app import ICON  # noqa: E402
from spaceit.engine import suggest  # noqa: E402
from spaceit.engine.drives import Drive  # noqa: E402
from spaceit.engine.scanner import DAY, Node, Scan  # noqa: E402
from spaceit.settings import Settings  # noqa: E402
from spaceit.ui.window import MainWindow  # noqa: E402

GB, MB = 1024 ** 3, 1024 ** 2
rng = random.Random(7)
NOW = time.mktime((2026, 12, 20, 12, 0, 0, 0, 0, -1))
# folder -> (extension, how many files, total GB)
DISK = {
    "Games/Star Harbor": [("pak", 26, 48), ("dll", 60, 1.4), ("exe", 3, 0.3), ("bank", 14, 5.2)],
    "Games/Pixel Kart": [("assets", 30, 11), ("ogg", 80, 2.1), ("dll", 40, 0.6)],
    "Users/Alex/Videos/Holiday 2026": [("mp4", 22, 38)],
    "Users/Alex/Videos/Recordings": [("mkv", 9, 27)],
    "Users/Alex/Pictures/Camera": [("jpg", 420, 3.4), ("cr3", 260, 9.2)],
    "Users/Alex/Downloads": [("zip", 18, 7.5), ("iso", 2, 11.2), ("exe", 24, 3.1), ("pdf", 60, 0.4)],
    "Users/Alex/Music": [("flac", 190, 6.8), ("mp3", 340, 2.7)],
    "Users/Alex/Documents": [("pdf", 120, 0.9), ("docx", 160, 0.3), ("pptx", 24, 0.8)],
    "Users/Alex/Projects/website": [("js", 900, 0.5), ("png", 140, 0.6), ("json", 300, 0.1)],
    "Users/Alex/Projects/game-prototype": [("blend", 12, 4.4), ("cs", 200, 0.02), ("wav", 60, 1.6)],
    "Users/Alex/AppData/Local/Temp": [("tmp", 400, 2.6), ("log", 90, 0.7)],
    "Program Files/Studio Suite": [("dll", 420, 5.1), ("exe", 30, 1.2), ("dat", 50, 2.2)],
    "Program Files/Browser": [("dll", 60, 0.7), ("pak", 90, 0.4)],
    "Windows/System32": [("dll", 1500, 6.2), ("exe", 380, 0.9), ("mui", 700, 0.3)],
    "Windows/WinSxS": [("dll", 1400, 7.4), ("manifest", 900, 0.2)],
    "Backup": [("7z", 6, 21), ("vhdx", 1, 18)],
}


def demo_scan() -> Scan:
    scan = Scan("C:\\")
    scan.root.name = scan.path = "C:\\"
    folders = {"": scan.root}
    for path, groups in DISK.items():
        steps = path.split("/")
        for depth in range(1, len(steps) + 1):
            key = "/".join(steps[:depth])
            if key not in folders:
                parent = folders["/".join(steps[:depth - 1])]
                folders[key] = Node(steps[depth - 1], parent, True)
                parent.children.append(folders[key])
                scan._folders.append(folders[key])
        folder = folders[path]
        for ext, count, total in groups:
            weights = [rng.paretovariate(1.3) for _ in range(count)]
            for number, weight in enumerate(weights, start=1):
                name = f"{steps[-1].split()[0].lower()}-{number:03d}.{ext}"
                folder.children.append(Node(name, folder, False, int(total * GB * weight / sum(weights)),
                                            NOW - rng.randrange(700 * 86400)))
    scan._finish()
    return scan


def save(window, name: str) -> None:
    for _ in range(6):
        app.processEvents()
        time.sleep(0.05)
    buffer = QBuffer()
    buffer.open(QBuffer.ReadWrite)
    window.grab().save(buffer, "PNG")
    image = Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGB")
    image.save(ROOT / "docs" / f"{name}.jpg", quality=88, optimize=True)
    print(name, image.size)


app = QApplication([])
theme.apply(app)
(ROOT / "docs").mkdir(exist_ok=True)
scan = demo_scan()
disks = [Drive("C:\\", "Windows", 476 * GB, 476 * GB - scan.root.size), Drive("D:\\", "Data", 1863 * GB, 120 * GB)]
programs: list = []
window = MainWindow(Settings(), ICON, find_drives=lambda: disks)
window.clean._find = lambda: []
for name, days in (("Holiday 2026", 140), ("game-prototype", 410), ("Backup", 260)):
    node = next(n for n in scan._folders if n.name == name)
    node.used = int(time.time() // DAY) - days
for name, days, size in (("Pixel Kart", 205, 13.7), ("Studio Suite", 330, 8.5), ("Photo Wizard 9", 512, 2.3),
                         ("Old VPN Client", 640, 0.2)):
    programs.append(suggest.Program(name, f"C:\\Games\\{name}" if name == "Pixel Kart" else f"C:\\Program Files\\{name}",
                                    time.time() - days * DAY, int(size * GB)))
window.suggest._find = lambda: suggest.Programs(programs, 12, [p.folder for p in programs] + ["C:\\Games\\Star Harbor"])
window.show()
save(window, "start")
window.scan = scan
window._show_result()
save(window, "map")
window.show_node(scan.stats.largest["video"][0])
window.map.result.types.items[0].click()
save(window, "highlight")
window.show_section("files")
window.files.table.selectRow(2)
save(window, "files")
window.clean.measured = True
for key, size, files in (("temp", 3.3 * GB, 490), ("browsers", 1.9 * GB, 8412), ("shaders", 2.4 * GB, 1204),
                         ("chat", 612 * MB, 2310), ("dumps", 840 * MB, 12), ("dev", 4.1 * GB, 15230),
                         ("bin", 6.7 * GB, 31)):
    window.clean._add(key, key not in ("dev", "bin"), "")
    window.clean.rows[key].set_result(int(size), files)
window.show_section("cleanup")
save(window, "cleanup")
window.show_section("suggest")
while window.suggest.programs is None:
    app.processEvents()
window.suggest.table.selectRow(0)
save(window, "suggestions")
window.show_section("map")
i18n.set_language("pl")
window.settings.language = "pl"
window.build()
save(window, "map-pl")
window.close()
