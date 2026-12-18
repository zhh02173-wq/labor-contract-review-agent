FROM python:3.14-slim

WORKDIR /app

# uv 装依赖（用锁文件保证可复现）
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev

COPY . .

# 模型跑在宿主机 Ollama 上，容器内只跑业务代码
ENV OLLAMA_BASE=http://host.docker.internal:11434
ENV LLM_MODEL=qwen2.5:7b
ENV EMBED_MODEL=qwen3-embedding:0.6b
ENV HOST=0.0.0.0
ENV PORT=8000

EXPOSE 8000

CMD ["/app/.venv/bin/python", "src/server.py"]
