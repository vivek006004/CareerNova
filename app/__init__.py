"""CareerNova AI application package.

Loads settings from the .env file in the project folder, if it exists.
A variable that is already set in the system environment wins over .env.
"""
import os
from pathlib import Path


def load_env_file(path):
    """Read KEY=VALUE lines from a file into os.environ."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file(Path(__file__).resolve().parent.parent / ".env")
