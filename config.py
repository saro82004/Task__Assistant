"""Settings, read from a .env file next to this script (real environment variables win)."""
import os
from urllib.parse import urlsplit
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _read_env_file(path: Path) -> dict:
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass
class Config:
    api_key: str
    base_url: str
    model: str
    host: str
    port: int
    db_path: str

    @property
    def is_local_ai(self) -> bool:
        host = (urlsplit(self.base_url).hostname or "").lower()
        return host in {"localhost", "127.0.0.1", "::1"}

    @property
    def ai_ready(self) -> bool:
        # A local model server (Ollama) needs no key.
        return bool(self.model) and (bool(self.api_key) or self.is_local_ai)


def load_config() -> Config:
    file_values = _read_env_file(ROOT / ".env")

    def get(name: str, default: str = "") -> str:
        return os.environ.get(name) or file_values.get(name) or default

    return Config(
        api_key=get("AI_API_KEY"),
        base_url=get("AI_BASE_URL", "http://localhost:11434/v1"),
        model=get("AI_MODEL", "qwen2.5:3b"),
        host=get("HOST", "127.0.0.1"),
        port=int(get("PORT", "8000")),
        db_path=get("DB_PATH", str(ROOT / "tasks.db")),
    )
