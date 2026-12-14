#!/bin/sh
set -eu
alembic upgrade head
python db/bootstrap.py
python -m db.seed.scale
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
