"""Opt-in NodeODM REST adapter. Only verified synthetic photos on loopback."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from io import BytesIO
import re
import time

import requests
from PIL import Image

from .card import key, ledger, marker, route


class NodeODM:
    """Task UUID is retained for polling after restart. Never auto-retry submission."""

    def __init__(self, port=3000):
        self.base = f"http://127.0.0.1:{int(port)}/task"
        self.http = requests.Session()
        self.http.trust_env = False

    def _request(self, method, path, **options):
        r = self.http.request(method, self.base+path, timeout=(5, 60),
                              allow_redirects=False, **options)
        if r.status_code != 200:
            r.close()
            raise IOError(f"Local NodeODM returned {r.status_code}")
        return r

    @staticmethod
    def _id(uuid):
        if not isinstance(uuid, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", uuid):
            raise ValueError("Invalid NodeODM task ID")
        return uuid

    def submit(self, survey, root):
        """Submit once. An unresolved submission needs manual reconciliation."""
        positions = route(survey)
        root = Path(root)
        provenance = marker(survey)
        state = root / (provenance.split()[-1]+".nodeodm")
        if state.exists():
            return self._id(state.read_text())
        images = []
        with closing(ledger(root)) as db:
            for digest, blob in db.execute("SELECT digest,jpeg FROM photos WHERE job=? ORDER BY row,col",
                                           (key(survey),)):
                if sha256(blob).hexdigest() != digest:
                    raise IOError("Corrupt image")
                with Image.open(BytesIO(blob)) as photo:
                    if photo.getexif().get(270) != provenance:
                        raise ValueError("Intake does not match current plan")
                images.append(("images", (digest+".jpg", blob, "image/jpeg")))
        if len(images) != len(positions):
            raise ValueError("Incomplete card")
        params = {"name": key(survey), "options": json.dumps([{"name": "dsm", "value": True}])}
        with state.open("x") as output:
            with self._request("POST", "/new", files=images, data=params) as response:
                uuid = self._id(response.json()["uuid"])
                output.write(uuid)
        return uuid

    def wait(self, uuid, timeout=3600, interval=5):
        end = time.monotonic()+timeout
        while True:
            with self._request("GET", f"/{self._id(uuid)}/info") as response:
                info = response.json()
            code = info["status"]["code"]
            if code == 40:
                return info
            if code not in (10, 20):
                raise RuntimeError(f"NodeODM stopped with status {code}")
            remaining = end-time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Poll the same task ID later")
            time.sleep(min(interval, remaining))

    def download(self, uuid, destination):
        """Save the output archive for independent inspection without extracting it."""
        target = Path(destination)
        digest = sha256()
        with self._request("GET", f"/{self._id(uuid)}/download/all.zip", stream=True) as response:
            with target.open("xb") as out:
                for chunk in response.iter_content(1024*1024):
                    out.write(chunk)
                    digest.update(chunk)
        return digest.hexdigest()
