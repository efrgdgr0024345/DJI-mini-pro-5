"""Check the Windows-friendly zipapp as a separate process without a display."""
import json
import platform
import subprocess
import sys
from urllib.request import build_opener, ProxyHandler, Request


def smoke(archive):
    print(platform.platform(), platform.machine())
    with subprocess.Popen([sys.executable, archive, "--no-browser"], stdout=subprocess.PIPE,
                          text=True) as server:
        try:
            url = server.stdout.readline().strip()
            if not url.startswith("http://127.0.0.1:"):
                raise RuntimeError("Missing local companion URL")
            http = build_opener(ProxyHandler({}))
            with http.open(url, timeout=5) as page:
                if b"Survey desk" not in page.read():
                    raise RuntimeError("Missing packaged resources")
            stamp = ""
            for action, state in [("status", "idle"), ("plan", "planned"),
                                  ("disconnect", "planned"), ("transfer", "awaiting_photos")]:
                request = Request(url + "/action/" + action, data=b"", headers={
                    "Origin": url, "X-Companion": "1", "X-View": stamp})
                with http.open(request, timeout=5) as response:
                    data = json.load(response)
                if data["state"] != state or not data["diagnostics"]["demo"]:
                    raise RuntimeError("Unexpected packaged state at " + action)
                if action == "disconnect" and data.get("error") != "DISCONNECTED":
                    raise RuntimeError("Expected interruption")
                stamp = data["stamp"]
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    smoke(sys.argv[1])
