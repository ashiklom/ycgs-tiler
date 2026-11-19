# syntax=docker/dockerfile:1
# Lambda container image (arm64, Python 3.14 managed base image; SnapStart-capable).
# Build:  docker buildx build --platform linux/arm64 -t ycgs-titiler .
# The same code as a batch image (PMTiles builds on AWS Batch):
#         docker buildx build --platform linux/arm64 --target batch -t ycgs-tiler-batch .

ARG PYTHON_VERSION=3.14

# region builder
# ---------------------------------------------------------------------------
# Builder: resolve the locked dependencies (titiler-cmr is a git dependency).
FROM public.ecr.aws/lambda/python:${PYTHON_VERSION} AS builder
RUN dnf install -y git findutils expat && dnf clean all
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
WORKDIR /build
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-dev --no-emit-project --no-hashes --output-file requirements.txt \
 && uv pip install --no-cache --compile-bytecode --target /asset -r requirements.txt
# Trim what Lambda never needs (tests, type stubs); keep .pyc for faster init.
RUN find /asset -type d \( -name tests -o -name test \) -prune -exec rm -rf {} + \
 && find /asset -name '*.pyi' -delete
# endregion builder

# region final
# ---------------------------------------------------------------------------
FROM public.ecr.aws/lambda/python:${PYTHON_VERSION} AS app
COPY --from=builder /asset ${LAMBDA_TASK_ROOT}
# rasterio's wheel links against the system libexpat, which the base image lacks
COPY --from=builder /usr/lib64/libexpat.so.1 /usr/lib64/
COPY src/ycgs_titiler ${LAMBDA_TASK_ROOT}/ycgs_titiler
RUN python -m compileall -q ${LAMBDA_TASK_ROOT}/ycgs_titiler \
 && python -c "from ycgs_titiler.handler import handler; print('import OK')"

# Batch: the PMTiles builder (python -m ycgs_titiler.pmtiles_build ...).
FROM app AS batch
ENV PYTHONPATH=/var/task
ENTRYPOINT ["python3", "-m", "ycgs_titiler.pmtiles_build"]

# region zip
# Zip packages for Lambda's managed Python runtime (no container image), built
# on the same base so native wheels match: `--target zip --output type=local,dest=DIR`
# gives DIR/tiler.zip (the whole app) and DIR/router.zip (the OGC dispatcher's
# front: no GDAL, xarray or numpy). Both are byte-identical across builds.
FROM builder AS zipbuild
COPY package/slim.py /build/slim.py
COPY src/ycgs_titiler /asset/ycgs_titiler
RUN mkdir -p /asset/lib && cp /usr/lib64/libexpat.so.1 /asset/lib/ \
 && python /build/slim.py /asset /tiler.zip --tarball
# The router: the dispatcher's metadata and routing; tiler-rendered tiles are invoked from the tiler function.
RUN uv pip install --no-cache --target /router "fastapi>=0.115" "httpx>=0.28" "mangum==0.19.0" "pyyaml>=6" \
      "anyio" "obstore" "pmtiles>=3.4" \
 && mkdir -p /router/ycgs_titiler/ogc \
 && cp /asset/ycgs_titiler/__init__.pyc /asset/ycgs_titiler/lookups.pyc \
       /asset/ycgs_titiler/router_handler.pyc /router/ycgs_titiler/ \
 && cp /asset/ycgs_titiler/ogc/*.pyc /asset/ycgs_titiler/ogc/products.yaml /router/ycgs_titiler/ogc/ \
 && python /build/slim.py /router /router.zip

FROM scratch AS zip
COPY --from=zipbuild /tiler.zip /router.zip /
# endregion zip

# Lambda (the default target: last stage).
FROM app AS lambda
CMD ["ycgs_titiler.handler.handler"]
# endregion final
