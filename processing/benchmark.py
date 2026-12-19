"""Measure the synthetic fixture. Run from the repository root on Linux."""
import json
from pathlib import Path
import resource
from tempfile import TemporaryDirectory
from time import perf_counter

from . import ingest, make_card, process


def size(folder):
    return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())


def benchmark():
    survey = json.loads((Path(__file__).resolve().parents[1]/"contracts/survey.json").read_text())
    with TemporaryDirectory() as base:
        root, card = Path(base)/"store", Path(base)/"card"
        make_card(survey, card)
        start = perf_counter()
        state = ingest([survey], card, root)
        output = process(survey, root)
        duration = perf_counter()-start
        start = perf_counter()
        retry = process(survey, root)
        if retry["artifacts"] != output["artifacts"]:
            raise RuntimeError("Restart changed output")
        print(json.dumps({"photos": state["imported"], "source_bytes": size(card),
                          "intake_and_render_s": duration, "restart_s": perf_counter()-start,
                          "storage_bytes": size(root), "coverage": output["metadata"]["coverage"],
                          "peak_rss_KiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          "outputs": output["artifacts"]}, indent=2))


if __name__ == "__main__":
    benchmark()
