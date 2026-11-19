# ycgs-tiler

Tile server experiments for the Yale Center for Geospatial Solutions (YCGS). The tiler used to live inside
[multi-resolution-new-haven](https://github.com/ycgs-lab/multi-resolution-new-haven) next to its front-end
(Bowerbird). This repository splits it out so it can be developed, benchmarked and evaluated on its own, and so
many front-ends can share one tiler and its cloud infrastructure.

This repository holds OpenTofu modules and code only. Deployments are stacks in
[ycgs-aws-infra](https://github.com/ycgs-lab/ycgs-aws-infra) (`stacks/ycgs-tiler/`) that call these modules.

Details are in [docs/](docs/).
