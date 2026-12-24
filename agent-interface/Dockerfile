FROM python:3.12-slim

LABEL io.modelcontextprotocol.server.name="io.github.modarresi1913/aionara-mgp" \
      org.opencontainers.image.title="AIONARA MCP Server" \
      org.opencontainers.image.description="AIONARA Machine Giving Protocol MCP server (local stdio transport)." \
      org.opencontainers.image.source="https://github.com/modarresi1913/AIONARA" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY server.py /app/server.py

USER 65532:65532
ENTRYPOINT ["python", "/app/server.py"]
