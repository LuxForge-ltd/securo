# syntax=docker/dockerfile:1.7
FROM python:3.14-slim

WORKDIR /app

# Install system deps for asyncpg
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Dependencies come from uv.lock (the source of truth — see scripts/lock.sh).
# The export never touches the lock (--frozen); pip then installs with hash
# checking, so the image only ever contains the exact audited versions. uv is
# removed afterwards — it is a build tool, not a runtime dependency.
# This layer is cached until pyproject.toml or uv.lock change.
COPY pyproject.toml uv.lock ./
# renovate: datasource=pypi depName=uv
RUN pip install --no-cache-dir uv==0.13.8 \
    && uv export --frozen --no-emit-project -o /tmp/requirements.txt \
    && pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt \
    && pip uninstall -y uv \
    && rm /tmp/requirements.txt

# LuxForge fork, sign-in hook 7 (LUXFORGE.md): with AUTH_MODE=luxforge the backend checks the
# requests its Gateway passes on with Foundry (the `luxforge` package), which is not on PyPI (an
# unrelated `luxforge` is). Left empty, the default, nothing is added and Securo signs people in
# itself. Otherwise pin a LuxForge-ltd source commit, with a read-only GitHub token as a secret:
#   --build-arg LUXFORGE_SPEC="luxforge[postgres,identity] @ git+https://github.com/LuxForge-ltd/foundry@<sha>" \
#   --secret id=GITHUB_TOKEN,env=GITHUB_TOKEN
ARG LUXFORGE_SPEC=""
RUN --mount=type=secret,id=GITHUB_TOKEN set -eu; \
    if [ -n "$LUXFORGE_SPEC" ]; then \
      case "$LUXFORGE_SPEC" in \
        *" @ git+https://github.com/LuxForge-ltd/foundry@"*) ;; \
        *) echo "LUXFORGE_SPEC must pin a LuxForge-ltd/foundry source commit: $LUXFORGE_SPEC" >&2; exit 1 ;; \
      esac; \
      apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*; \
      if [ -s /run/secrets/GITHUB_TOKEN ]; then \
        git config --global url."https://x-access-token:$(cat /run/secrets/GITHUB_TOKEN)@github.com/".insteadOf "https://github.com/"; \
      fi; \
      pip install --no-cache-dir "$LUXFORGE_SPEC"; \
      rm -f /root/.gitconfig; \
      if [ -s /run/secrets/GITHUB_TOKEN ] && grep -rqsF "$(cat /run/secrets/GITHUB_TOKEN)" /root /tmp /usr/local/lib; then \
        echo "The GITHUB_TOKEN secret was left in the image" >&2; exit 1; \
      fi; \
    fi

COPY . .
# The project itself: deps are already satisfied above, so --no-deps keeps
# this layer from re-resolving anything outside the lock.
RUN pip install --no-cache-dir --no-deps -e .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
