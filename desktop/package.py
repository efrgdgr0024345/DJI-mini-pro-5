"""Build a portable UI simulator using only the standard library."""
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED


def build(destination):
    source = Path(__file__).resolve().parent
    with ZipFile(destination, "x", compression=ZIP_DEFLATED) as app:
        app.writestr("__main__.py", "import sys\nsys.argv.append('--demo')\n"
                     "from desktop.server import main\nmain()\n")
        for name in ("__init__.py", "server.py", "simulator.py", "index.html", "app.js", "style.css", "icons.json"):
            app.write(source / name, "desktop/" + name)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m desktop.package OUTPUT.pyz")
    build(sys.argv[1])
