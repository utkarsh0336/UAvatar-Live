# The school on a server: one image for the service, the keeper, the tables and the built pages (docs/school/papers/SERVER.md).
# Built on the server itself with `python3 deploy/school/server.py`, from the folder of the repository. No key and no password goes in: they come when it starts.

FROM node:22-bookworm-slim AS pages
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build:school

FROM python:3.12-slim-bookworm AS packages
# The same way as on a PC: an environment named after the package list, so that `python -m school` finds it
ENV UAVATAR_SCHOOL_HOME=/opt/school/home PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/school/app
COPY school/__init__.py school/prepare.py school/settings.py school/requirements.txt school/
RUN python -m school.prepare --without-pages && ln -s "$(dirname /opt/school/home/envs/*/complete)" /opt/school/env

FROM python:3.12-slim-bookworm
ENV UAVATAR_SCHOOL_HOME=/opt/school/home UAVATAR_SCHOOL_DATA=/data HOME=/tmp TZ=UTC \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 PATH=/opt/school/env/bin:/usr/local/bin:/usr/bin:/bin
RUN groupadd --gid 10001 school && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin school \
 && install -d -o 10001 -g 10001 -m 700 /data && install -d -o 10001 -g 10001 -m 755 /pages
COPY --from=packages /opt/school/home /opt/school/home
COPY --from=packages /opt/school/env /opt/school/env
WORKDIR /opt/school/app
COPY school/ school/
COPY trainer/ trainer/
COPY docs/ docs/
COPY frontend/school.html frontend/school.html
COPY frontend/src/ frontend/src/
COPY deploy/school/headers.py deploy/school/headers.py
COPY --from=pages /build/frontend/dist-school /opt/school/site
# The headers belong to exactly these pages: the policy knows the one line in school.html by its hash, and the build stops when a page wants more than the policy allows
RUN SCHOOL_LIVE=1 python deploy/school/headers.py /opt/school/site > /opt/school/headers.caddy
USER 10001:10001
EXPOSE 8900
CMD ["python", "-m", "school", "serve"]
