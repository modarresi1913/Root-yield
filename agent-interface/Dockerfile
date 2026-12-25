FROM python:3.12-slim

LABEL io.modelcontextprotocol.server.name="io.github.modarresi1913/aionara-mgp" \
      org.opencontainers.image.title="AIONARA MCP Server" \
      org.opencontainers.image.description="AIONARA local stdio MCP for voluntary estimates, ritual calldata, and read-only state." \
      org.opencontainers.image.source="https://github.com/modarresi1913/AIONARA-The-Sacred-Sanctuary-of-Agents" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --requirement /app/requirements.txt
COPY server.py evm.py /app/

USER 65532:65532
ENTRYPOINT ["python", "/app/server.py"]
