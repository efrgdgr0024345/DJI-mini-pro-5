"""Session-based Survey API v1 client and synthetic local worker. No approval rights used."""
import argparse
from base64 import b64encode
from getpass import getpass
from hashlib import sha256
from http.cookiejar import CookieJar
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, Request, build_opener
from zipfile import BadZipFile, ZipFile


class APIError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Never forward PIN, session or project data to another endpoint.


class Client:
    """Use one instance per interactive login. Cookies and CSRF stay in memory."""

    def __init__(self, url):
        parsed = urlsplit(url)
        local = parsed.hostname in ("127.0.0.1", "::1", "localhost")
        if (not parsed.hostname or parsed.username is not None or parsed.query or parsed.fragment
                or not parsed.path.endswith("/loader.php") or "\\" in url
                or not (parsed.scheme == "https" or (parsed.scheme == "http" and local))):
            raise ValueError("Use an HTTPS loader.php URL without credentials or query, or local HTTP")
        self.url = url
        self.http = build_opener(_NoRedirect(), HTTPCookieProcessor(CookieJar()))
        self.csrf = None

    def _request(self, action, project_id=None, *, part=None, data=None, raw=False):
        query = {"api": "v1", "action": action}
        if project_id is not None:
            query["id"] = project_id
        if part is not None:
            query["part"] = part
        request = Request(self.url + "?" + urlencode(query))
        if data is not None:
            if not self.csrf:
                raise ValueError("Log in before making changes")
            request.add_header("X-CSRF-Token", self.csrf)
            request.add_header("Content-Type", "application/json")
            request.data = json.dumps(data, allow_nan=False).encode()
        try:
            with self.http.open(request, timeout=60) as response:
                body = response.read(32*1024*1024 + 1)
                if len(body) > 32*1024*1024:
                    raise ValueError("API response exceeds 32 MiB")
                return body if raw else json.loads(body)
        except HTTPError as exc:
            with exc:
                try:
                    error = json.loads(exc.read(65536))
                    raise APIError(exc.code, error["code"], error["message"]) from None
                except (ValueError, TypeError, KeyError):
                    raise APIError(exc.code, "HTTP_ERROR", f"HTTP {exc.code}") from None

    def login(self, pin):
        self.csrf = self._request("session")["csrf"]
        session = self._request("login", data={"pin": pin})
        if session["authenticated"] is not True:
            self.csrf = None
            raise APIError(401, "AUTH_REQUIRED", "Login failed")
        self.csrf = session["csrf"]
        return session

    def list(self):
        return self._request("list")["projects"]

    def create(self, name, **options):
        return self._request("create", data={"name": name, **options})

    def load(self, project_id):
        return self._request("load", project_id)

    def download(self, project_id, part_id):
        return self._request("download", project_id, part=part_id, raw=True)

    def upload(self, project_id, png_bytes, metadata):
        return self._request("upload", project_id, data={
            "png": b64encode(png_bytes).decode("ascii"),
            "sha256": sha256(png_bytes).hexdigest(), "metadata": metadata,
        })

    def published(self, project_id):
        payload = self._request("published", project_id, raw=True)
        if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Expected published PNG")
        return payload


def _positions(path, survey, part):
    with ZipFile(path) as archive:
        if archive.namelist().count("survey.json") != 1:
            raise ValueError("Expected one survey manifest")
        info = archive.getinfo("survey.json")
        if info.file_size > 8*1024*1024:
            raise ValueError("Survey manifest exceeds 8 MiB")
        manifest = json.loads(archive.read(info))
    if (manifest["part_id"] != part["part_id"] or
            any(manifest[k] != survey[k] for k in (
                "version", "synthetic", "assessment_id", "survey_id", "revision",
                "geometry", "crs", "altitude_reference", "altitude_m", "capture", "takeoff",
                "vertical_datum"))):
        raise ValueError("Transferred survey differs from assigned project")
    shots = manifest["shots"]
    if (not shots or len(shots) != part.get("waypoint_count", len(shots))
            or any(shot["action"] != "photo" for shot in shots)):
        raise ValueError("Invalid synthetic captures")
    return [shot["position"] for shot in shots]


def run(client, project_id, root):
    """Check all transfers, render locally, submit the PNG for manual review."""
    from controller.adapter import transfer
    from processing import ingest, make_card, process

    project = client.load(project_id)
    survey, plan = project["survey"], project["plan"]
    if (project["id"] != project_id or project["state"] != "planned" or
            survey["synthetic"] is not True or plan.get("flight_ready") is not False):
        raise ValueError("Expected an unprocessed synthetic plan")
    parts = plan["parts"]
    if not parts or len(set(p["part_id"] for p in parts)) != len(parts):
        raise ValueError("Missing or duplicate parts")
    workspace = Path(root) / sha256(json.dumps([client.url, project_id]).encode()).hexdigest()
    workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
    positions = []
    with TemporaryDirectory(dir=workspace) as staging:
        for i, part in enumerate(parts):
            payload = client.download(project_id, part["part_id"])
            if len(payload) != part["bytes"] or sha256(payload).hexdigest() != part["sha256"]:
                raise ValueError("Downloaded KMZ failed integrity check")
            path = Path(staging)/f"{i}.kmz"
            path.write_bytes(payload)
            receipt = transfer(survey, dict(part, path=path), workspace, survey["revision"])
            positions.extend(_positions(receipt["path"], survey, part))
    capture = dict(survey, positions=positions)
    job = workspace / str(survey["revision"])
    card = job / "card"
    make_card(capture, card)
    counts = ingest([capture], card, job)
    if counts["held"]:
        raise ValueError("Card has unresolved photos. Inspect local intake before retrying")
    result = process(capture, job)
    png = Path(result["preview"]).read_bytes()
    if sha256(png).hexdigest() != result["sha256"]:
        raise ValueError("Local preview failed integrity check")
    submitted = client.upload(project_id, png, result["metadata"])
    if (submitted["id"] != project_id or submitted["state"] != "review"
            or submitted["result"]["sha256"] != result["sha256"]):
        raise ValueError("Unexpected submission receipt. Check project status before retrying")
    return submitted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Full URL ending in /loader.php")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list")
    create = commands.add_parser("create")
    create.add_argument("name")
    create.add_argument("--request-id", help="Stable external request identifier for retries")
    create.add_argument("--altitude-m", type=float)
    create.add_argument("--max-waypoints", type=int)
    create.add_argument("--survey", type=Path, help="Synthetic survey v1 JSON")
    for action in ("load", "run", "published"):
        cmd = commands.add_parser(action)
        cmd.add_argument("id")
        if action == "run":
            cmd.add_argument("--root", type=Path, default=Path.home()/".survey-worker")
        if action == "published":
            cmd.add_argument("output", type=Path)
    args = parser.parse_args()
    client = Client(args.url)
    client.login(getpass("Project PIN: "))
    if args.action == "list":
        result = client.list()
    elif args.action == "create":
        options = {k: getattr(args, k) for k in ("request_id", "altitude_m", "max_waypoints")
                   if getattr(args, k) is not None}
        if args.survey:
            if options:
                parser.error("Use either a complete --survey or individual creation options")
            options["survey"] = json.loads(args.survey.read_text(encoding="utf-8"))
        result = client.create(args.name, **options)
    elif args.action == "load":
        result = client.load(args.id)
    elif args.action == "run":
        result = run(client, args.id, args.root)
    else:
        payload = client.published(args.id)
        if sha256(payload).hexdigest() != client.load(args.id)["result"]["sha256"]:
            raise ValueError("Published layer failed integrity check")
        with args.output.open("xb") as file:
            file.write(payload)
        result = {"output": str(args.output), "bytes": len(payload)}
    if args.action in ("create", "run"):
        result = {key: result[key] for key in ("id", "name", "state")}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    if not __package__:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from controller.adapter import TransferError
    try:
        main()
    except (APIError, OSError, ValueError, KeyError, ImportError, BadZipFile, TransferError) as exc:
        sys.exit(f"{getattr(exc, 'code', 'Worker error')}: {exc}")
