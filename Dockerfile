# 应用镜像：Python 3.12（与本机 .venv 一致）+ uv 按 uv.lock 锁定安装依赖
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_DEFAULT_INDEX=https://mirrors.cloud.tencent.com/pypi/simple/ \
    TZ=Asia/Shanghai

# tzdata：slim 不含时区库，APScheduler 与 zoneinfo 依赖它
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -i https://mirrors.cloud.tencent.com/pypi/simple uv==0.11.14

WORKDIR /app

# 先装依赖：代码改动不会击穿这一层缓存
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# 再放代码（.dockerignore 已排除 .venv / .env / logs / tests 等）
COPY . .

EXPOSE 8010

CMD [".venv/bin/python", "main.py"]
