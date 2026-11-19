"""Empty a back-end's CloudFront cache: uv run bench/invalidate.py <dev-tiler|ogc|hybrid|pmtiles> (aws-sso)."""

import sys

from targets import invalidate

for backend in sys.argv[1:]:
    invalidate(backend)
    print(f"{backend}: invalidated")
