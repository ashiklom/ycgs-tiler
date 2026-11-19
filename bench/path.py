"""The benchmark path lives with the tiler (ycgs_titiler.ogc.path) so the PMTiles sample covers it exactly."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tiler" / "src"))
from ycgs_titiler.ogc.path import *  # noqa: E402, F403
from ycgs_titiler.ogc.path import Step, View, steps, tiles_in_view, views  # noqa: E402, F401

if __name__ == "__main__":
    import runpy

    runpy.run_module("ycgs_titiler.ogc.path", run_name="__main__")
