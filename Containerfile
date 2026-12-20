# Builds and tests everything. The result is files, not an image to run:
#
#     podman build --output dist .
#
# (or: docker build -f Containerfile --output dist .)

# Application: Linux, Linux with sanitizers, and Windows executables
FROM docker.io/library/ubuntu:24.04@sha256:b70dd3c4c01054b2d52f59986b17a9b070612a0a8eee1bc8a8dde885bd120e18 AS app
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates cmake g++ g++-mingw-w64-x86-64-posix make \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src/app
COPY app/ .
RUN for preset in linux sanitize windows; do \
      cmake --preset $preset && cmake --build --preset $preset --parallel || exit 1; \
    done

# Licences of everything that is compiled into the executables
RUN mkdir /licences \
 && cp ../build/linux/_deps/json-src/LICENSE.MIT /licences/nlohmann-json.txt \
 && cp ../build/linux/_deps/pcre2-src/LICENCE.md /licences/pcre2.txt \
 && cp /usr/share/doc/libc6-dev/copyright /licences/glibc-linux-only.txt \
 && cp /usr/share/doc/libstdc++-13-dev/copyright /licences/gcc-runtime.txt \
 && cp /usr/share/doc/mingw-w64-x86-64-dev/copyright /licences/mingw-w64-windows-only.txt

# Tests of the Linux executables, the policy schema and the web server
FROM app AS app-test
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3-venv \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY server/requirements.txt server/
COPY tests/requirements.txt tests/
RUN python3 -m venv /venv && /venv/bin/pip install --no-cache-dir -r tests/requirements.txt
COPY docs/policy.schema.json docs/
COPY pytest.ini .
COPY server/ server/
COPY tests/ tests/
RUN /venv/bin/python -m pytest -q tests server/tests --junitxml=/test-report.xml \
      --app build/linux/url-filter --app build/sanitize/url-filter

# Chrome extension. The tests come before the build, so that a failure stops it.
FROM docker.io/library/node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS extension
WORKDIR /src/extension
COPY extension/package.json extension/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY extension/ .
RUN npm run check && npm test && npm run build

# Builders skip stages that the last one does not use. Copying the report makes the
# tests run, and makes a failing test stop the build.
FROM scratch AS package
COPY --from=app-test /test-report.xml /
COPY --from=app /src/build/linux/url-filter /linux/
COPY --from=app /src/build/windows/url-filter.exe /windows/
COPY --from=extension /src/build/extension /extension
COPY --from=app /licences /licences
COPY install/ /
