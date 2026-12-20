"""Offline clickable UI fixture. No survey software or remote services required."""
import base64
import math
import struct
import zlib


def sample_image():
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data)))

    pixels = bytearray()
    for y in range(128):
        pixels.append(0)
        for x in range(128):
            level = int(26 * math.sin(x / 13) + 21 * math.sin((x + y) / 10) + x * y % 13)
            if abs(x - 69 - math.sin(y / 19) * 24) < 4:
                pixels.extend((46, 128, 151))
            else:
                pixels.extend((112 + level, 146 + level, 76 + level))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 128, 128, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(png).decode()


class Demo:
    def __init__(self, number=1):
        self.number = number
        self.data = dict(state="idle", assessment_id=f"A{number:02}", survey_id=f"S{number:02}",
                         revision=2, parts=0, imported=0, duplicates=0, held=0, ready_to_upload=False,
                         geometry={"type": "Polygon", "coordinates": [
                             [[0, 0], [3, 0], [3, 1], [2, 1], [2, 3], [0, 3], [0, 0]],
                             [[.6, .6], [1, .6], [1, 1], [.6, 1], [.6, .6]]]})

    def action(self, name):
        d = self.data
        state = d["state"]
        if name == "status":
            return dict(d)
        if state == "idle" and name == "plan":
            lines = []
            for i in range(15):
                y = i / 5 + .1
                spans = [(0, .6), (1, 3)] if .6 < y < 1 else [(0, 3 if y < 1 else 2)]
                for a, b in spans:
                    lines.append({"type": "Feature", "properties": {"kind": "track"},
                                  "geometry": {"type": "LineString", "coordinates": [[a, y], [b, y]]}})
            d.update(state="planned", parts=1, preview={"type": "FeatureCollection", "features": lines})
        elif state == "planned" and name == "disconnect":
            d.update(error="DISCONNECTED", message="USB disconnected. Reconnect to retry.")
            return dict(d)
        elif state == "planned" and name == "transfer":
            d.update(state="awaiting_photos")
        elif state in ("awaiting_photos", "processing") and name == "import" and not d["ready_to_upload"]:
            d.update(state="processing", duplicates=d["duplicates"] + d["imported"], imported=24)
        elif state == "processing" and name == "process" and not d["ready_to_upload"]:
            d.update(ready_to_upload=True)
        elif state == "processing" and d["ready_to_upload"] and name == "interrupt":
            d.update(error="INTERRUPTED", message="Upload paused. Resume the same revision.")
            return dict(d)
        elif state == "processing" and d["ready_to_upload"] and name == "upload":
            d.update(state="review", preview_png=sample_image())
        elif state == "review" and name == "approve":
            d.update(state="published")
        elif state == "published" and name == "new":
            self.__init__(self.number + 1)
        else:
            raise ValueError("Invalid action for this step")
        self.data.update(error=None, message="")
        return dict(self.data)

    def close(self):
        pass
