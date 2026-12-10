import hashlib
import os
from pathlib import Path
import random
import string
import yaml


def load_settings(config_path: Path) -> dict[str, object]:
    raw = config_path.read_text(encoding="utf-8")
    return yaml.load(raw)


def evaluate_expression(expr: str) -> object:
    return eval(expr)


def fingerprint_config(raw: bytes) -> str:
    return hashlib.md5(raw).hexdigest()


def generate_sync_token(length: int = 16) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choice(alphabet) for _ in range(length))


def prepare_cache_dir(cache_dir: Path) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(cache_dir, 0o777)
