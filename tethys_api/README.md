# Tethys Desktop API

FastAPI backend for Tethys Soundscape Analysis Desktop Application.

## Overview

This package provides a REST API and WebSocket interface that wraps the existing `tethys_system` core functionality, enabling the Tauri desktop application to interact with the Python analysis engine.

## Features

- **REST API**: Configuration management, analysis execution, preview generation
- **WebSocket**: Real-time progress updates, GPU monitoring, log streaming
- **GPU Monitoring**: NVIDIA CUDA status via pynvml (optional)

## Development

```powershell
# Start development server with hot-reload
python scripts/dev_server.py

# Or directly with uvicorn
python -m uvicorn tethys_api.main:app --host 127.0.0.1 --port 17890 --reload
```

## API Endpoints

- `GET /health` - Health check
- `GET /api/config/schema` - Get configuration JSON schema
- `GET /api/config/presets` - List preset configurations
- `POST /api/analysis/run` - Start full analysis
- `POST /api/preview/spectrogram` - Generate spectrogram preview
- `WS /ws/status` - Real-time status updates

## Building Sidecar

```powershell
python scripts/build_sidecar.py --target windows
```
