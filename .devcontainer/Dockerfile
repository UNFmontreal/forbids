FROM mcr.microsoft.com/devcontainers/python:3.13

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir 'flit>=3.8.0'

ENV FLIT_ROOT_INSTALL=1

# Pre-install project dependencies (runtime + test/dev extras) so they are cached in the image.
# flit needs a readme and the module (with __version__, as version is dynamic) to resolve the project.
WORKDIR /tmp/forbids-deps
COPY pyproject.toml .
RUN touch README.md \
    && mkdir -p src/forbids \
    && echo '__version__ = "0.0.0"' > src/forbids/__init__.py \
    && python -m flit install --only-deps --deps develop \
    && cd / \
    && rm -rf /tmp/forbids-deps /root/.cache/pip

WORKDIR /
