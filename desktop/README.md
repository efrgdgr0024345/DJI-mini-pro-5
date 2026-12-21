# Survey desk

A local companion for the synthetic survey in [the shared contract](../contracts/README.md). It opens the default browser on a random loopback port. All interface code and graphics are local. No flight, real RC 2 write, physical photo import or production publication is available.

## Run

From the repository root with Python 3.10 or later, try the independent UI fixture on Windows or Linux.

```console
python -m desktop --demo
```

For the full workflow, use the Python interpreter and PHP installation described in the [project instructions](../README.md). Set PHP_BIN if the executable isn't on PATH. To keep synthetic job data across restarts, use a dedicated private directory outside the repository.

```console
python -m desktop --root ../survey-session
```

Omit `--root` for a temporary integrated session. Add `--survey PATH` only on first use of a fresh directory to load a custom synthetic v1 JSON file. To resume, start with the same root and omit `--survey`. Run one process per directory. Use `--no-browser` for manual launch and `--port N` for a fixed loopback port. Ctrl+C exits. Reload to refresh state after external BAL approval.

1. Generate a plan. Check tracks, footprints, exclusions, gaps and mission part estimates.
2. Simulate a USB disconnect, then reconnect and retry. The integrated workflow verifies the synthetic archive read-back.
3. Insert a synthetic card and reinsert it. Check that duplicates increase without increasing the imported total.
4. Build the preview. Interrupt the upload and resume it. Compare the imagery and track using the map toggle.
5. In integrated mode, open the BAL map and enter the local assessor code shown in the companion. Verify the correct survey and review state. Keep that code private.
6. Check the approval box, approve locally and verify the published map. Start another assessment from the completion screen.

**Windows observation.** Add `--watch-windows` to poll removable drive and portable device counts using Windows PowerShell and CIM every five seconds. Open Diagnostics for a fresh snapshot. An empty object means the query failed. Device events never start jobs, inspect files, identify an RC 2 or authorise transfer. The buttons inject synthetic device events independently of the observer. The JSON export includes runtime versions, counts and up to 40 recent events. It omits survey content, tokens and exception messages.

The service binds to IPv4 loopback and checks browser origin, host, request header and a fingerprint of the current view for actions. Refresh on a stale view. Use a trusted single-user machine only. Local processes can act as the simulated assessor. Never tunnel or expose this server to the network.

## Package and verify

```console
python -m desktop.package ../survey-desk.pyz
python ../survey-desk.pyz
python -m unittest -v desktop.test_desktop
python -m desktop.browser_test
python -m desktop.browser_test --integrated
```

The portable zip application needs Python and a browser. It contains the standalone simulator only and refuses to overwrite an existing archive. No third-party runtime code is bundled. The browser checks need Playwright for Python and Chromium. Install with `python -m pip install playwright` and `python -m playwright install chromium` in a test environment, or set CHROMIUM to a compatible executable. WORKER_PYTHON selects the integrated interpreter, defaulting to /usr/bin/python3 on Linux. The tests create a disposable workspace and close their servers.

## Handoff

- `server.py` adapts the supervisor's Session, serves the local interface and observes Windows counts. `__main__.py` starts the companion. `simulator.py` and `package.py` support the portable fixture.
- `index.html`, `style.css` and `app.js` display progress, mission parts, geographic previews and local diagnostics. Projection uses a small-site approximation. A gap count describes sampled gaps only.
- `test_desktop.py` passed five tests on Linux, including simulated device changes, stale approval rejection and diagnostic privacy. `browser_test.py` passed against the packaged stub and integrated synthetic workflow in Chromium on Linux. Both exercised disconnect, duplicate card, interrupted upload, approval and a fresh assessment. The integrated check also decoded the BAL map overlay and checked its boundary, identity and approval status.
- The packaged simulator passed on GitHub-hosted Windows and Windows 11 Arm runners. Still outstanding are integrated target-laptop execution, real device enumeration, signed distribution, controller compatibility, actual photogrammetry and pilot-supervised field evidence. First test the Windows observer with an empty reader and a disposable card, then compare the counts before and after a read-only RC 2 connection. Record false positives and any prompts. No automatic writes are required.

### Survey Desk icon on Windows

Keep the packaged simulator in a permanent writable folder. Run `python survey-desk.pyz --shortcut` once on Windows. It creates **Survey Desk.lnk** and **Survey Desk.ico** beside the archive. Copy the shortcut to your desktop and keep the icon and simulator in their original folder. This leaves the system-wide Python file association unchanged. The cPanel dashboard also offers the Windows icon separately.
