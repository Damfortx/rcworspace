# syntax=docker/dockerfile:1
# RC Plane Workshop (public version). Build from the repository root:  docker build -f deploy/Dockerfile -t mech3d-public .
FROM python:3.11-slim@sha256:9c900dea9e8fb7e16277c179b555cc72d29a352dbc33cff48ad5a0412fd5bfc7 AS base

FROM base AS deps
# The geometry engine (OpenCASCADE) links to these, but never draws: only the libraries themselves, without the 250 MB of graphics drivers.
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libx11-6 && mkdir /gl && cd /usr/lib/x86_64-linux-gnu \
 && cp -a libGL.so.1* libGLX.so.0* libGLdispatch.so.0* libX11.so.6* libxcb.so.1* libXau.so.6* libXdmcp.so.6* libexpat.so.1* /gl/ && (cp -a libbsd.so.0* libmd.so.0* /gl/ || true)
COPY deploy/requirements.txt deploy/requirements-web.txt deploy/slim.py /tmp/
RUN pip install --no-cache-dir --no-compile --require-hashes --only-binary :all: -r /tmp/requirements.txt -r /tmp/requirements-web.txt && python /tmp/slim.py
RUN python -m compileall -q -j 0 --invalidation-mode unchecked-hash /usr/local/lib/python3.11/site-packages || true
RUN python -c "import build123d, ezdxf, PIL, scipy.ndimage, fastapi, uvicorn, brotli, websockets"
ADD --checksum=sha256:1ee2f935c4f555814b388e87b5ef78a44856bd2e9d0feb88643a6e193fb42856 https://registry.npmjs.org/three/-/three-0.160.0.tgz /tmp/three.tgz
RUN mkdir -p /v/three/build /v/three/examples/jsm && cd /tmp && tar xzf three.tgz \
 && cp package/build/three.module.min.js /v/three/build/three.module.js && cp package/LICENSE /v/three/ \
 && cp -r --parents package/examples/jsm/controls package/examples/jsm/environments package/examples/jsm/utils /v/ \
 && mv /v/package/examples/jsm/* /v/three/examples/jsm/ && rm -r /v/package

# Everything that is published, and nothing else (.dockerignore is an allow list).  docker build --target src --output DIR  copies it out.
FROM scratch AS src
COPY . /

FROM base
RUN useradd --uid 10001 --no-create-home --home-dir /tmp/home --shell /usr/sbin/nologin mech3d \
 && pip uninstall -y -q pip setuptools wheel 2>/dev/null || true
COPY --from=deps /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=deps /gl/ /usr/lib/x86_64-linux-gnu/
COPY --from=deps /v/three /srv/vendor/three
COPY --from=src / /srv/
WORKDIR /srv
RUN ldconfig && MECH3D_WORK=/tmp/check HOME=/tmp/check python deploy/check.py && ( [ ! -f deploy/ready/index.json ] || python deploy/precompute.py --check ) && rm -rf /tmp/check && python -m compileall -q --invalidation-mode unchecked-hash /srv/app /srv/mech3d
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp/home XDG_CACHE_HOME=/tmp/home/.cache PORT=8080 MECH3D_DATA=/data
USER 10001
EXPOSE 8080
# start.sh: if the platform starts it as root (needed once to make the /data volume writable), it drops to user 10001 before anything else.
ENTRYPOINT ["sh", "/srv/deploy/start.sh"]
CMD ["python", "-m", "app.public"]
