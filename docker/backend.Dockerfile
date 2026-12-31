FROM python:3.10-slim AS cpp-builder
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake libopencv-dev python3-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /src/cpp
COPY cpp/ .
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DFV_BUILD_TESTS=OFF \
 && cmake --build build -j "$(nproc)" \
 && python3 -c "import shutil,glob; f=glob.glob('build/factoryvision_core*/factoryvision_core*.so'); shutil.copy(f[0], '/factoryvision_core.so')"

FROM python:3.10-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
COPY ai/ ./ai/
COPY plc_simulator/ ./plc_simulator/
COPY mqtt/ ./mqtt/
COPY scripts/ ./scripts/
COPY --from=cpp-builder /factoryvision_core.so /app/cpp/build/factoryvision_core.so
ENV FV_STORAGE_DIR=/data/storage
RUN mkdir -p /data/storage/images /data/storage/models /data/storage/demo
EXPOSE 8000
CMD ["sh", "-c", "python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000"]
