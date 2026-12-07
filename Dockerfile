# syntax=docker/dockerfile:1

ARG PYTHON_VERSION=3.13

# ---------------------------------------------------------------------------
# Builder: install forbids and its dependencies into an isolated virtualenv
# ---------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_COMPILE=1 \
    FLIT_ROOT_INSTALL=1 \
    PYTHONDONTWRITEBYTECODE=1

# flit lives in the builder's system python only, so it (and its deps) never reach the venv.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install 'flit>=3.8,<4' \
    && python -m venv /opt/venv

WORKDIR /src

# Install dependencies first (cached layer as long as pyproject.toml is unchanged).
# flit needs a readme and the module with __version__ (dynamic version) to resolve the project.
COPY pyproject.toml ./
RUN --mount=type=cache,target=/root/.cache/pip \
    mkdir -p src/forbids \
    && touch README.md \
    && echo '__version__ = "0.0.0"' > src/forbids/__init__.py \
    && flit install --only-deps --deps production --python /opt/venv/bin/python \
    && rm -rf src README.md

# Install the package itself (non-editable, no deps: already installed above).
COPY README.md LICENSE ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/pip \
    /opt/venv/bin/pip install --no-deps .

# Trim the virtualenv: drop build tooling, bytecode caches, bundled test suites
# (e.g. pandas/tests, numpy/*/tests, scipy/*/tests) and C sources / headers / static libs.
RUN /opt/venv/bin/python -m pip uninstall -y pip setuptools wheel \
    && find /opt/venv -type d \( -name __pycache__ -o -name tests \) -prune -exec rm -rf {} + \
    && find /opt/venv -type f \( -name '*.py[co]' -o -name '*.pyx' -o -name '*.pxd' -o -name '*.c' -o -name '*.h' -o -name '*.a' \) -delete

# ---------------------------------------------------------------------------
# Runtime: slim python image + the trimmed virtualenv only
# ---------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS runtime

LABEL org.opencontainers.image.title="forbids" \
      org.opencontainers.image.description="forBIDS - BIDS protocol compliance validation" \
      org.opencontainers.image.source="https://github.com/UNFmontreal/forbids" \
      org.opencontainers.image.licenses="MIT"

ENV PATH="/opt/venv/bin:${PATH}" \
    VIRTUAL_ENV=/opt/venv \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp

# Note: deleting files from the base image here would not shrink it (layers are additive).
RUN useradd --uid 1000 --no-create-home --shell /usr/sbin/nologin forbids

COPY --from=builder /opt/venv /opt/venv

USER forbids
WORKDIR /data

ENTRYPOINT ["forbids"]
CMD ["--help"]
