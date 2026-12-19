"""Local synthetic BAL fixture and synchronous, resumable client."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
from contextlib import contextmanager
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler


class SiteError(Exception):
    def __init__(self, status, error):
        self.status = status
        self.code = error["code"]
        self.retryable = error["retryable"]
        super().__init__(error["message"])


class Site:
    def __init__(self, url, device_token, assessor_token):
        self.url = url
        self.device_token = device_token
        self.assessor_token = assessor_token
        self.http = build_opener(ProxyHandler({}))

    def request(self, action, survey, data=None, *, assessor=False):
        token = self.assessor_token if assessor else self.device_token
        query = urlencode({key: survey[key] for key in
                           ("assessment_id", "survey_id", "revision", "part_id")})
        request = Request(self.url + "/" + action + "?" + query,
                          None if data is None else json.dumps(data).encode(),
                          {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        try:
            with self.http.open(request, timeout=10) as result:
                return result.read() if action == "image" else json.load(result)
        except HTTPError as error:
            with error:
                raise SiteError(error.code, json.load(error)) from None

    def map_url(self, survey):
        return self.url + "/?" + urlencode({key: survey[key] for key in
                                           ("assessment_id", "survey_id", "revision", "part_id")})

    def create(self, survey, parts=None):
        return self.request("create", survey, {"survey": survey, "parts": [
            {k: part[k] for k in ("part_id", "sha256", "bytes")} for part in parts or []
        ]}, assessor=True)

    def job(self, survey):
        return self.request("job", survey)

    def progress(self, survey, state):
        return self.request("progress", survey, {"state": state})

    def upload(self, survey, png_path, metadata, interrupt=False):
        payload = Path(png_path).read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        prior = self.job(survey).get("upload") or {}
        offset = prior.get("offset", 0)
        # A final chunk can be retried after its acknowledgement is lost.
        if offset >= len(payload):
            offset = max(0, len(payload) - 262144)
        while True:
            limit = min(262144, max(1, len(payload) // 2)) if interrupt else 262144
            chunk = payload[offset:offset + limit]
            response = self.request("upload", survey, {
                "bytes": len(payload), "sha256": digest, "metadata": metadata,
                "offset": offset, "chunk": base64.b64encode(chunk).decode(),
                "chunk_sha256": hashlib.sha256(chunk).hexdigest(),
            })
            if interrupt or response["complete"]:
                return response
            offset = response["offset"]

    def approve(self, survey):
        upload = self.job(survey)["upload"]
        return self.request("approve", survey, {"sha256": upload["sha256"]}, assessor=True)

    def layers(self, survey):
        return self.request("layers", survey)


@contextmanager
def local_site(root, php="php", assessment_id="A01"):
    """Launch a loopback-only test service. Reuse root to resume prior state."""
    root = Path(root).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host = "127.0.0.1:" + str(sock.getsockname()[1])
    site = Site("http://" + host, secrets.token_urlsafe(), secrets.token_urlsafe())
    env = dict(os.environ, BAL_ROOT=str(root), BAL_ASSESSMENT=assessment_id,
               BAL_DEVICE=site.device_token, BAL_ASSESSOR=site.assessor_token)
    with subprocess.Popen([str(php), "-d", "display_errors=0", "-S", host, "router.php"],
                          cwd=Path(__file__).parent.resolve(), env=env,
                          stderr=subprocess.DEVNULL) as server:
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("PHP failed to start")
                try:
                    with site.http.open(site.url + "/health", timeout=1) as response:
                        if json.load(response) == {"ready": True}:
                            break
                except URLError:
                    time.sleep(.05)
            else:
                raise RuntimeError("Site unavailable")
            yield site
        finally:
            server.terminate()
