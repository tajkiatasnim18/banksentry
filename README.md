# Night Watch

FastAPI implementation of the BYTE CITY Night Watch service.

## Run

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Use one worker because session state is in memory.

## Test

```bash
pytest -q
```

## Docker

```bash
docker build -t night-watch .
docker run --rm -p 8000:8000 night-watch
```

The host can terminate HTTPS; the container serves HTTP on port 8000.
