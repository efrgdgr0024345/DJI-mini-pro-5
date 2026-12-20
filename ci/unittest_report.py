"""Expose failing synthetic test names and traces in GitHub check annotations."""
import os
import sys
import unittest


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if os.environ.get("GITHUB_ACTIONS"):
        for test, trace in result.failures + result.errors:
            report = trace.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            print(f"::error title={test.id()}::{report}")
    sys.exit(0 if result.wasSuccessful() and result.testsRun else 1)
