"""Local companion orchestration. All inputs and device events are synthetic."""
from base64 import b64encode
from hashlib import sha256
import json
import os
import re
from pathlib import Path
import subprocess
from threading import RLock
from zipfile import ZipFile

from bal.client import SiteError, local_site
from controller.adapter import TransferError, transfer
from processing import ingest, make_card, process

REPO = Path(__file__).resolve().parent
STATES = ["planned", "transferred", "awaiting_photos", "processing", "review", "published"]


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    temp.replace(path)


class Session:
    """One active synthetic assessment per private workspace, retained across restarts."""

    def __init__(self, root: Path, survey_path=None):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.server = None
        self.php = os.environ.get("PHP_BIN", "php")
        self.index = self.root / "active.json"
        if survey_path is not None and self.index.exists():
            raise ValueError("Use a fresh workspace for a new survey or omit --survey to resume")
        self._open(json.loads(self.index.read_text()) if self.index.exists() else 1, survey_path)

    def _open(self, number, survey_path=None):
        self.number = number
        self.folder = self.root / f"assessment-{number}"
        self.folder.mkdir(exist_ok=True)
        self.record = self.folder / "session.json"
        self.data = json.loads(self.record.read_text()) if self.record.exists() else {}
        if "survey" in self.data:
            self.survey = self.data["survey"]
        else:
            source = Path(survey_path) if survey_path else REPO / "contracts/survey.json"
            self.survey = json.loads(source.read_text(encoding="utf-8"))
            if survey_path is None:
                self.survey.update(assessment_id=f"A{number:02}", survey_id=f"S{number:02}")
            if (self.survey.get("synthetic") is not True or self.survey.get("version") != 1 or
                    not all(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", self.survey.get(k, ""))
                            for k in ("assessment_id", "survey_id"))):
                raise ValueError("Expected synthetic survey v1 with valid assessment and survey IDs")
            self.data["survey"] = self.survey
            save(self.record, self.data)
        self.server = local_site(self.root / "site", php=self.php,
                                 assessment_id=self.survey["assessment_id"])
        self.site = self.server.__enter__()
        save(self.index, number)

    def close(self):
        with self.lock:
            if self.server:
                self.server.__exit__(None, None, None)
                self.server = None

    def _job(self):
        if not self.data.get("created"):
            return {"state": "idle"}
        return self.site.job(self.survey)

    def _snapshot(self, message="", error=None):
        job = self._job()
        survey = self.survey
        result = self.data.get("result")
        plan = self.data.get("plan", {})
        view = {k: survey[k] for k in ("assessment_id", "survey_id", "revision", "geometry")}
        view.update(state=job["state"], message=message, parts=len(plan.get("parts", [])),
                    preview=plan.get("preview"), ready_to_upload=bool(result),
                    imported=self.data.get("imported", 0), duplicates=self.data.get("duplicates", 0),
                    held=self.data.get("held", 0), resumed_bytes=self.data.get("resumed_bytes", 0),
                    upload_offset=(job.get("upload") or {}).get("offset", 0))
        view["altitude_m"] = survey["altitude_m"]
        view["part_details"] = [
            dict(part_id=p["part_id"], waypoint_count=p["waypoint_count"],
                 estimated_seconds=p["estimated_seconds"],
                 state=job.get("parts", {}).get(p["part_id"], "planned"))
            for p in plan.get("parts", [])
        ]
        if error:
            view["error"] = error
        if result:
            png = Path(result["preview"]).read_bytes()
            if sha256(png).hexdigest() != result["sha256"]:
                raise ValueError("Local preview digest mismatch")
            view.update(preview_png="data:image/png;base64," + b64encode(png).decode(),
                        metadata=result["metadata"])
        if job["state"] in ("review", "published"):
            view.update(map_url=self.site.map_url(survey), assessor_token=self.site.assessor_token)
        return view

    def _advance(self, target):
        job = self._job()
        for part_id, state in job["parts"].items():
            if STATES.index(state) < STATES.index(target):
                self.site.progress(dict(self.survey, part_id=part_id), target)

    def _plan(self):
        if "plan" not in self.data:
            request = self.folder / "request.json"
            save(request, self.survey)
            out = self.folder / "plan"
            out.mkdir(exist_ok=True)
            run = subprocess.run([self.php, str(REPO / "planner/plan.php"), str(request), str(out)],
                                 check=True, capture_output=True, timeout=60)
            self.data.update(plan=json.loads(run.stdout), survey=self.survey)
            save(self.record, self.data)
        self.site.create(self.survey, parts=self.data["plan"]["parts"])
        self.data["created"] = True
        save(self.record, self.data)
        return self._snapshot("Inspect coverage and exclusions. Preview only, terrain unknown.")

    def _perform(self, name):
        if name == "status":
            return self._snapshot()
        job = self._job()
        state = job["state"]
        if name == "new" and state == "published":
            self.close()
            number = self.number + 1
            while (self.root / f"assessment-{number}").exists() or any(
                    json.loads(record.read_text())["survey"]["assessment_id"] == f"A{number:02}"
                    for record in self.root.glob("assessment-*/session.json")):
                number += 1
            self._open(number)
            return self._snapshot("New synthetic assessment")
        if name == "plan" and state == "idle":
            return self._plan()
        if name in ("disconnect", "transfer") and state in ("planned", "transferred"):
            positions = []
            resumed = 0
            for part in self.data["plan"]["parts"]:
                receipt = transfer(self.survey, part, self.root / "simulator",
                                   job["survey"]["revision"], disconnect=name == "disconnect")
                resumed += receipt["resumed_bytes"]
                with ZipFile(receipt["path"]) as archive:
                    manifest = json.loads(archive.read("survey.json"))
                if (manifest["part_id"] != part["part_id"] or
                        any(manifest[k] != self.survey[k] for k in ("assessment_id", "survey_id", "revision"))):
                    raise ValueError("Transferred mission identity mismatch")
                positions.extend(shot["position"] for shot in manifest["shots"])
            self.data.update(resumed_bytes=resumed, positions=positions)
            save(self.record, self.data)
            self._advance("transferred")
            self._advance("awaiting_photos")
            return self._snapshot("Simulated read-back verified. Insert the synthetic card.")
        if name == "import" and state in ("awaiting_photos", "processing"):
            capture = dict(self.survey, positions=self.data["positions"])
            card = self.folder / "card"
            if not self.data.get("card_ready"):
                make_card(capture, card)
                self.data["card_ready"] = True
                save(self.record, self.data)
            counts = ingest([capture], card, self.folder / "worker")
            self.data.update(imported=counts["imported"] + counts["duplicates"],
                             duplicates=counts["duplicates"], held=counts["held"])
            save(self.record, self.data)
            if counts["imported"] or counts["duplicates"]:
                self._advance("processing")
            return self._snapshot(f'{counts["imported"]} added, {counts["duplicates"]} duplicates, {counts["held"]} held')
        if name == "process" and state == "processing" and not self.data.get("result"):
            result = process(dict(self.survey, positions=self.data["positions"]), self.folder / "worker")
            self.data["result"] = result
            save(self.record, self.data)
            return self._snapshot("Synthetic mosaic ready. Ground height and slope withheld.")
        if name in ("interrupt", "upload") and state == "processing" and self.data.get("result"):
            result = self.data["result"]
            if sha256(Path(result["preview"]).read_bytes()).hexdigest() != result["sha256"]:
                raise ValueError("Local preview digest mismatch")
            response = self.site.upload(self.survey, result["preview"], result["metadata"],
                                        interrupt=name == "interrupt")
            if not response["complete"]:
                return self._snapshot("Upload paused. Retry to resume.", "INTERRUPTED")
            return self._snapshot("Inspect the uploaded layer before approving.")
        if name == "approve" and state == "review":
            if job["upload"]["sha256"] != self.data["result"]["sha256"]:
                raise ValueError("Unexpected uploaded artifact")
            self.site.approve(self.survey)
            return self._snapshot("Assessor approved the layer on the local fixture.")
        return self._snapshot("Action unavailable at this stage.", "INVALID_STATE")

    def action(self, name):
        with self.lock:
            try:
                return self._perform(name)
            except (SiteError, TransferError) as exc:
                if name == "status":
                    raise
                return self._snapshot(str(exc), exc.code)
