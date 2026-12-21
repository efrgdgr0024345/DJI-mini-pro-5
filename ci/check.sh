#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export WORKER_PYTHON=${WORKER_PYTHON:-/usr/bin/python3}
php planner/test.php
"$WORKER_PYTHON" -m ci.unittest_report controller.test_adapter controller.test_exports processing.test_processing desktop.test_desktop tests.test_workflow
BAL_BROWSER_TEST=1 python3 -m ci.unittest_report bal.test_site
python3 -m desktop.browser_test
python3 -m desktop.browser_test --integrated
python3 -m ci.unittest_report standalone.test_api standalone.test_startup
python3 -m standalone.test_loader
