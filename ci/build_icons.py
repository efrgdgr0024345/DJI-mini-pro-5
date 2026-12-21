"""Render the loader's original vector mark with Chromium. Run after editing the SVG."""
from base64 import b64encode
from pathlib import Path
import json
import os
import struct

from playwright.sync_api import sync_playwright


def ico(images):
    offset = 6 + 16 * len(images)
    directory = struct.pack('<HHH', 0, 1, len(images))
    for size, data in images.items():
        directory += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return directory + b''.join(images.values())


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    svg = (root/'loader.php').read_text().split("<<<'MARK'\n")[1].split('\nMARK\n')[0]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM', '/usr/bin/chromium'))
        page = browser.new_page()
        page.set_content('<style>body { margin:0 } svg { width:100%; height:100% }</style>' + svg)
        icons = {}
        for size in (16, 32, 48, 64, 180, 192, 256, 512):
            page.set_viewport_size(dict(width=size, height=size))
            icons[size] = page.screenshot(omit_background=True)
        browser.close()
    assets = {f'{size}.png': icons[size] for size in (64, 180, 192, 512)}
    assets['survey.ico'] = ico({size: icons[size] for size in (16, 32, 48, 64, 256)})
    # Existing one-file installers include JSON in their release allowlist.
    (root/'desktop/icons.json').write_text(json.dumps({
        name: b64encode(blob).decode() for name, blob in assets.items()
    }, indent=2) + '\n')
