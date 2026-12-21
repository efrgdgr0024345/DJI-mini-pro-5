"""Serve only the companion assets and a fixed set of synthetic session actions."""
import argparse
from base64 import b64decode
from functools import lru_cache
from collections import deque
from contextlib import ExitStack
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from hashlib import sha256
import json
import os
import signal
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import threading
import webbrowser


ACTIONS = {"status", "plan", "transfer", "disconnect", "import", "process",
           "interrupt", "upload", "approve", "new"}
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


@lru_cache(maxsize=1)
def icons():
    data = json.loads(files("desktop").joinpath("icons.json").read_text(encoding="utf8"))
    return {name: b64decode(value, validate=True) for name, value in data.items()}


def windows_counts():
    """Count removable volumes and portable devices. Never read files or serials."""
    command = """
    $ErrorActionPreference = 'Stop'
    $volumes = @(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=2')
    $portable = @(Get-CimInstance Win32_PnPEntity -Filter "PNPClass='WPD' AND Present=True")
    Write-Output $volumes.Count
    Write-Output $portable.Count
    """
    shell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    output = subprocess.check_output(
        [str(shell), "-NoProfile", "-NonInteractive", "-Command", command],
        stderr=subprocess.DEVNULL, timeout=10, text=True, creationflags=0x08000000)
    volumes, portable = map(int, output.split())
    return {"removable": volumes, "portable": portable}


class Companion:
    def __init__(self, session, demo=False):
        self.session = session
        self.demo = demo
        self.lock = threading.RLock()
        self.history = deque(maxlen=40)
        self.devices = None

    def observe(self, counts):
        with self.lock:
            if self.devices != counts:
                self.devices = counts
                self.record("devices", "changed" if counts else "unavailable")

    def watch(self, stop):
        while not stop.is_set():
            try:
                self.observe(windows_counts())
            except (OSError, subprocess.SubprocessError, ValueError):
                self.observe({})
            stop.wait(5)

    def record(self, action, outcome):
        self.history.appendleft({
            "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "action": action, "outcome": outcome,
        })

    def diagnostics(self):
        with self.lock:
            return {"platform": platform.system(), "architecture": platform.machine(),
                    "python": platform.python_version(), "demo": self.demo,
                    "devices": self.devices, "events": list(self.history)}

    @staticmethod
    def stamp(data):
        # Bind commands to the assessment and exact review layer visible in this tab.
        fields = ("assessment_id", "survey_id", "revision", "state", "ready_to_upload", "preview_png")
        return sha256(json.dumps([data.get(k) for k in fields]).encode()).hexdigest()

    def run(self, name, stamp):
        with self.lock:
            try:
                if name != "status" and stamp != self.stamp(self.session.action("status")):
                    return 409, {"failure": "Stale view"}
                snapshot = self.session.action(name)
            except Exception as exc:
                # Keep credentials, file paths and raw subprocess output out of the browser.
                self.record(name, "failed")
                return 409, {"failure": type(exc).__name__}
            if name != "status":
                self.record(name, "paused" if snapshot.get("error") else "complete")
            return 200, {**snapshot, "stamp": self.stamp(snapshot), "diagnostics": self.diagnostics()}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self, status, content=b"", mime="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mime if mime.startswith("image/") else mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        if self.headers.get("Host") != self.server.authority:
            return self.respond(403)
        if self.path == "/favicon.ico":
            return self.respond(200, icons()["survey.ico"], "image/x-icon")
        if self.path in ("/64.png", "/180.png"):
            return self.respond(200, icons()[self.path[1:]], "image/png")
        if self.path not in ASSETS:
            return self.respond(404)
        asset, mime = ASSETS[self.path]
        self.respond(200, files("desktop").joinpath(asset).read_bytes(), mime)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.authority
                or self.headers.get("Origin") != "http://" + self.server.authority
                or self.headers.get("X-Companion") != "1"):
            return self.respond(403)
        if self.path == "/diagnostics":
            return self.respond(200, json.dumps(self.server.app.diagnostics()).encode())
        action = self.path.removeprefix("/action/")
        if action not in ACTIONS or self.path != "/action/" + action:
            return self.respond(404)
        status, body = self.server.app.run(action, self.headers.get("X-View"))
        self.respond(status, json.dumps(body).encode())


def serve(app, port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.authority = "127.0.0.1:" + str(server.server_port)
    server.app = app
    return server


def windows_shortcut():
    """Create an opt-in shortcut alongside the Windows simulator, without changing associations."""
    archive = Path(sys.argv[0]).resolve()
    if sys.platform != "win32" or archive.suffix.lower() != ".pyz":
        raise SystemExit("Run the packaged .pyz on Windows to create a shortcut.")
    icon = archive.with_name("Survey Desk.ico")
    link = archive.with_name("Survey Desk.lnk")
    if link.exists() or (icon.exists() and icon.read_bytes() != icons()["survey.ico"]):
        raise SystemExit("An existing shortcut or different icon is in this folder.")
    if not icon.exists():
        with icon.open("xb") as output:
            output.write(icons()["survey.ico"])
    script = """
    $ErrorActionPreference = 'Stop'
    $shell = New-Object -ComObject WScript.Shell
    $item = $shell.CreateShortcut($env:DESK_LINK)
    $item.TargetPath = $env:DESK_PYTHON
    $item.Arguments = '"' + $env:DESK_ARCHIVE + '"'
    $item.IconLocation = $env:DESK_ICON + ',0'
    $item.Save()
    $saved = $shell.CreateShortcut($env:DESK_LINK)
    if ($saved.IconLocation.Split(',')[0] -ne $env:DESK_ICON) { throw 'Icon verification failed' }
    """
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                   check=True, env=dict(os.environ, DESK_PYTHON=sys.executable, DESK_LINK=str(link),
                                        DESK_ARCHIVE=str(archive), DESK_ICON=str(icon)))
    print(link)


def main():
    parser = argparse.ArgumentParser(description="Run the local BAL survey companion")
    parser.add_argument("--demo", action="store_true", help="use the standalone UI simulator")
    parser.add_argument("--survey", type=Path, help="custom synthetic v1 survey for a fresh workspace")
    parser.add_argument("--root", type=Path, help="integrated session workspace")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--watch-windows", action="store_true", help="observe device counts only")
    parser.add_argument("--shortcut", action="store_true", help="create a Windows shortcut beside the .pyz")
    args = parser.parse_args()
    if args.shortcut:
        return windows_shortcut()
    if args.demo and args.survey:
        parser.error("--survey requires integrated mode")
    if args.watch_windows and sys.platform != "win32":
        parser.error("--watch-windows requires Windows")
    if sys.platform == "win32":
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    with ExitStack() as stack:
        if args.demo:
            from .simulator import Demo
            session = Demo()
        else:
            from workflow import Session
            root = args.root or Path(stack.enter_context(tempfile.TemporaryDirectory()))
            root.mkdir(parents=True, exist_ok=True)
            session = Session(root.resolve(), survey_path=args.survey) if args.survey else Session(root.resolve())
        stack.callback(session.close)
        app = Companion(session, args.demo)
        server = stack.enter_context(serve(app, args.port))
        if args.watch_windows:
            stop = threading.Event()
            stack.callback(stop.set)
            threading.Thread(target=app.watch, args=(stop,), daemon=True).start()
        url = "http://" + server.authority
        print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
