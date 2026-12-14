# Official python:3.14-slim image (PSF licence, Debian base); built locally, not published.
FROM python:3.14-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agent agent
COPY api api
COPY prompts prompts
COPY scripts scripts
RUN python scripts/make_stats_db.py
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
