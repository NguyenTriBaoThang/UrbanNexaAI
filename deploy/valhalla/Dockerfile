FROM python:3.13-slim-bookworm AS engine
WORKDIR /opt/walking
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt && python -c "import valhalla"

FROM engine AS build
COPY graph.py pilot.osm.pbf source.json ./
RUN python graph.py

FROM engine
COPY --from=build /opt/walking/tiles ./tiles
COPY --from=build /opt/walking/network.json ./
COPY graph.py service.py ./
USER 65532:65532
EXPOSE 8002
HEALTHCHECK --interval=15s --timeout=4s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8002/status',timeout=3).read()"]
CMD ["python", "-m", "uvicorn", "service:app", "--host", "0.0.0.0", "--port", "8002", "--no-access-log"]
