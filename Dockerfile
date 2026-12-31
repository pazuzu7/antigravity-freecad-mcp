# Headless FreeCAD MCP server (Streamable HTTP)
# Build: docker build -t antigravity-freecad-mcp .
# Run:   docker run --rm -p 8765:8765 antigravity-freecad-mcp

FROM python:3.12-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    FREECAD_MCP_MODE=headless \
    FREECAD_MCP_TRANSPORT=streamable-http \
    FREECAD_MCP_HTTP_HOST=0.0.0.0 \
    FREECAD_MCP_HTTP_PORT=8765

# Install FreeCAD headless CLI (freecadcmd) and minimal runtime libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
    freecad-python3 \
    freecad \
    libgl1 \
    libxkbcommon0 \
    xvfb \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY workbench ./workbench
COPY antigravity-plugin ./antigravity-plugin

RUN pip install --no-cache-dir .

EXPOSE 8765

CMD ["freecad-mcp", "--mode", "headless", "--transport", "streamable-http", "--http-host", "0.0.0.0", "--http-port", "8765"]
