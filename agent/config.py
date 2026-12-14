"""Settings from environment variables, with .env as a fallback (python-dotenv not needed for 5 keys)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_env = ROOT / ".env"
if _env.exists():
    for line in _env.read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.split(" #")[0].strip())

CONTACT = os.environ.get("CONTACT", "https://github.com/hemantb16/research-report-agent")
OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:8b")
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://agent:agent@localhost:5440/agent")
DUCKDB_PATH = ROOT / os.environ.get("DUCKDB_PATH", "data/stats.duckdb")
