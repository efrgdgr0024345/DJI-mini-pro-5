# RC 2 adapter

## Run the synthetic transfer

Python 3.10+ with its standard library suffices. Run from the repository root.

```sh
python -B -m unittest discover -s controller -v
```

Call `controller.adapter.transfer(survey, part, root, current_revision, disconnect=False)` with the v1 synthetic survey, one trusted planner part (`part_id`, local `path`, `sha256`, optional `bytes`), the path to a private simulator directory and the latest authorised revision from the server. Refresh that revision before each call. Never select a real device, a shared folder or a directory writable by other users. The caller must bind the artifact to its authenticated survey and check mission semantics. This adapter verifies bytes only.

A successful dictionary includes `state=transferred`, identity, verified slot path, byte count and digest, `simulated=True`, `duplicate` and `resumed_bytes`. A later revision can replace that simulated slot. A slot is keyed by assessment, survey and part. Its ledger rejects older revisions and conflicting content. Transfers use local file locking, a verified partial, a backup of any prior accepted payload, atomic replacement and final verification. A failed final read-back restores the prior payload. A retry after an interrupted ledger update checks the actual slot before proceeding. These are local filesystem guarantees. No assumption about equivalent MTP operations is safe.

On `TransferError`, keep the prior workflow state and record `code`, `message` and `retryable`. Pass `disconnect=True` on the first attempt to simulate unplugging. On `DISCONNECTED`, reconnect and retry without the flag using the same verified source and identity. A changed partial, changed slot or digest conflict requires inspection. Keep suspect files separate and start a new private simulation if needed. A successful transfer provides no evidence of flight.

## First hardware check, read-only

Requires an interactive Windows desktop with Windows PowerShell 5.1, Explorer MTP support and a USB data cable. No Windows or hardware results are claimed. Keep all originals, names, hashes and device identifiers private.

1. Record Windows architecture, firmware versions, DJI Fly build and camera mode. Create a disposable photo-action mission in DJI Fly. Connect by USB, record prompts and stop on any request to format, restore or overwrite.
2. Run the first command below. Candidates include other virtual devices. Confirm the intended device by disconnecting and reconnecting. Replace each example label with the exact locally observed display name. Navigate one folder at a time. No mission path is assumed.
3. Enable filename extensions in Explorer. Export only the selected disposable KMZ. The script copies from the device into a new local folder under `%LOCALAPPDATA%`. Keep this folder private. If the file is missing, ambiguous, inaccessible or incomplete, stop. The script never copies to the controller.

```powershell
.\controller\discover.ps1
.\controller\discover.ps1 -Device 'device label'
.\controller\discover.ps1 -Device 'device label' -Folder @('storage', 'folder')
.\controller\discover.ps1 -Device 'device label' -Folder @('storage', 'folder') -ExportKmz 'disposable.kmz'
```

4. Repeat after reconnect. Compare the two independent files locally using Python. The command checks matching SHA-256 and ZIP integrity and reports common member presence without printing coordinates. It refuses files over 64 MiB compressed or expanded, or over 1,024 entries.

```powershell
python -m controller.check_exports 'first local path' 'second local path'
```

5. Record only redacted findings and prompts. Inspect identifiers, camera actions and height references privately before any later comparison. Native restoration, Windows ARM64 operation, real disconnect recovery, controller preview and pilot-supervised flight remain open. Any device write requires separate explicit owner approval and a verified backup of a disposable slot. This component contains no device writer.

## Handoff

`adapter.py` implements the local simulator. `discover.ps1` contains the Windows-only discovery and export procedure. `check_exports.py` provides the offline comparison. `test_adapter.py` and `test_exports.py` cover recovery, revision and digest conflicts, locking, backup and independent archive checks. All tests use temporary synthetic data. No external packages or copied controller tools are required.
