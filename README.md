# ArchaeoFinder Backend — Google Cloud Vision API

FastAPI Backend für visuelle Ähnlichkeitssuche mit Domain-Filter.

## Setup

```bash
pip install fastapi uvicorn google-cloud-vision python-dotenv
```

## Environment Variables

```bash
GOOGLE_APPLICATION_CREDENTIALS=path/to/service-account-key.json
ALLOWED_ORIGINS=http://localhost:3000,https://archaeofinder.de
```

## Run

```bash
uvicorn main:app --reload --port 8000
```

## API Endpoints

- `POST /api/visual-search` — Bild hochladen, ähnliche Artefakte finden
- `GET /health` — Health Check
