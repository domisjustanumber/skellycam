# script-purpose: local-study (one run of the H.264 rows of full certify through the product, ADR-G01A)
"""Run only the H.264 rows of a full certify run through the product function `run._h264`, with the candidates of the
PyAV wheel of this system, and print the time of each part and the rows as JSON. No camera.

Run it under the exclusive test lock: `uv run python decisions/scripts/run_h264_rows.py`.
"""

import json
import time

from skellycam.core.certify import catalog, run


def main():
    run.PROGRESS_GAP_S = 0.0
    t0 = time.monotonic()
    codecs = run._h264_candidates("full")
    rows = {name: None for encoder in codecs[0] for name in catalog.h264_encoder_names(encoder)}
    rows |= {name: None for route in codecs[1] for name in catalog.h264_route_names(route)}

    def progress(message):
        if message["step"]:
            print(round(time.monotonic() - t0, 1), message["step"]["name"], flush=True)

    run._h264(rows, run._Stops(None, None), run._Progress(progress, "full"), codecs)
    print(json.dumps(dict(seconds=round(time.monotonic() - t0, 1), codecs=codecs, rows=rows), indent=1))


if __name__ == "__main__":  # each spawn child imports this file again
    main()
