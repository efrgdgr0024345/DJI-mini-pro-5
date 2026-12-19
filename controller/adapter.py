"""Local, synthetic RC 2 slot emulator. No hardware write support."""

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


class TransferError(Exception):
    def __init__(self, code, message, retryable=False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


def _digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _atomic(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except OSError:
            stream.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def _lock(path):
    # Local filesystem lock releases automatically on process exit.
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_NB | fcntl.LOCK_EX)
        except OSError as exc:
            raise TransferError("BUSY", "Retry after the other transfer finishes", True) from exc
        yield


def _check(path, expected):
    if _digest(path) != expected:
        raise TransferError("DIGEST_MISMATCH", "Verification failed for " + path.name)


def _stage(source, path, digest, disconnect):
    # Resume only a byte-for-byte verified prefix. A damaged partial is never used.
    with source.open("rb") as incoming:
        offset = 0
        if path.exists():
            with path.open("rb") as old:
                for block in iter(lambda: old.read(65536), b""):
                    if incoming.read(len(block)) != block:
                        raise TransferError("DIGEST_MISMATCH", "Damaged partial transfer")
                    offset += len(block)
        with path.open("ab") as out:
            block_size = max(1, min(65536, source.stat().st_size // 2))
            for block in iter(lambda: incoming.read(block_size), b""):
                out.write(block)
                if disconnect:
                    out.flush()
                    os.fsync(out.fileno())
                    raise TransferError("DISCONNECTED", "Reconnect and retry the same part", True)
            out.flush()
            os.fsync(out.fileno())
    _check(path, digest)
    return offset


def _save(path, state):
    _atomic(path, json.dumps(state, sort_keys=True).encode())


def _install(folder, source, incoming, disconnect):
    ledger = folder / "state.json"
    slot = folder / "slot.kmz"
    backup = folder / "backup.kmz"
    partial = folder / "partial"
    if ledger.exists():
        state = json.loads(ledger.read_text("utf-8"))
    else:
        if any(p.exists() for p in (slot, backup, partial)):
            raise TransferError("UNKNOWN_SLOT", "Unmanaged contents, refusing write")
        state = {"current": None, "pending": None}

    current, pending = state["current"], state["pending"]
    # A process may have exited after replacement but before updating the ledger.
    actual = _digest(slot) if slot.exists() else None
    if pending and actual == pending["sha256"] and pending.get("installing"):
        current = {k: pending[k] for k in ("revision", "sha256")}
        pending = None
        _save(ledger, {"current": current, "pending": None})
    if actual != (current and current["sha256"]):
        raise TransferError("DIGEST_MISMATCH", "Slot changed outside the simulator")
    latest = pending or current
    if latest and incoming["revision"] < latest["revision"]:
        raise TransferError("STALE_REVISION", "A newer revision was already seen")
    if latest and incoming["revision"] == latest["revision"]:
        if incoming["sha256"] != latest["sha256"]:
            raise TransferError("CONTENT_CHANGED", "Issue a new revision for changed content")
        if not pending:
            return slot, True, 0
    if not pending or pending["revision"] != incoming["revision"]:
        partial.unlink(missing_ok=True)
        _save(ledger, {"current": current, "pending": incoming})

    offset = _stage(source, partial, incoming["sha256"], disconnect)
    if current:
        _atomic(backup, slot.read_bytes())
        _check(backup, current["sha256"])
    _save(ledger, {"current": current, "pending": dict(incoming, installing=True)})
    os.replace(partial, slot)
    try:
        _check(slot, incoming["sha256"])
    except (OSError, TransferError):
        try:
            if current:
                _check(backup, current["sha256"])
                _atomic(slot, backup.read_bytes())
                _check(slot, current["sha256"])
            else:
                slot.unlink()
        except (OSError, TransferError) as exc:
            raise TransferError("ROLLBACK_FAILED", "Stop and inspect simulated storage") from exc
        raise
    _save(ledger, {"current": incoming, "pending": None})
    return slot, False, offset


def transfer(survey, part, root, current_revision, disconnect=False):
    """Transfer a verified part to trusted, private simulator storage only."""
    if survey.get("synthetic") is not True or survey.get("version") != 1:
        raise TransferError("SIMULATION_ONLY", "Only synthetic v1 surveys are supported")
    revision = survey.get("revision")
    if type(revision) is not int or revision < 1 or type(current_revision) is not int:
        raise TransferError("INVALID_REQUEST", "Positive integer revision required")
    if revision != current_revision:
        raise TransferError("STALE_REVISION", "Refresh the assigned survey")
    identity = [survey.get("assessment_id"), survey.get("survey_id"), part.get("part_id")]
    if not all(isinstance(v, str) and v.strip() for v in identity):
        raise TransferError("INVALID_REQUEST", "Missing transfer identity")
    digest = part.get("sha256")
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise TransferError("INVALID_REQUEST", "Expected lowercase SHA-256")
    if not isinstance(part.get("path"), (str, Path)):
        raise TransferError("INVALID_REQUEST", "Expected a local part path")
    source = Path(part["path"])
    key = sha256(json.dumps(identity).encode()).hexdigest()
    base = Path(root) / "bal-simulator-v1"
    folder = base / key
    try:
        size = source.stat().st_size
        if not source.is_file() or not size or part.get("bytes", size) != size:
            raise TransferError("INVALID_REQUEST", "Invalid file or byte count")
        _check(source, digest)
        for directory in (base, folder):
            if directory.is_symlink():
                raise TransferError("UNSAFE_PATH", "Simulator links are not supported")
            directory.mkdir(parents=True, exist_ok=True)
        if any(p.is_symlink() for p in folder.iterdir()):
            raise TransferError("UNSAFE_PATH", "Simulator links are not supported")
        with _lock(folder / "lock"):
            slot, duplicate, offset = _install(
                folder, source, {"revision": revision, "sha256": digest}, disconnect
            )
    except OSError as exc:
        raise TransferError("IO_ERROR", "Check local storage and retry", True) from exc
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise TransferError("INVALID_STATE", "Invalid simulator ledger") from exc
    return {
        "assessment_id": identity[0], "survey_id": identity[1], "part_id": identity[2],
        "revision": revision, "state": "transferred", "sha256": digest, "bytes": size,
        "path": str(slot.resolve()), "duplicate": duplicate, "resumed_bytes": offset,
        "simulated": True,
    }
