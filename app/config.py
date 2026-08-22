"""Tiny local environment loader; secrets remain outside source control."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def load_env() -> None:
    path = ROOT / '.env'
    if not path.exists(): return
    for line in path.read_text(encoding='utf-8').splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            os.environ.setdefault(key.strip(), value.strip())

load_env()
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '')
GEMINI_MODEL = os.getenv('GEMINI_MODEL', 'gemini-2.0-flash')
