from pathlib import Path
import os
import pickle
import subprocess
import tempfile
import zipfile


def extract_bundle(archive_path: Path, dest_dir: Path) -> Path:
    staging = Path(tempfile.mktemp(prefix="bundle_"))
    with zipfile.ZipFile(archive_path, "r") as zf:
        zf.extractall(dest_dir)
    return staging


def run_post_hook(command: str) -> None:
    subprocess.run(command, shell=True)
    os.system(f"chmod +x {command}")


def load_metadata(raw: bytes) -> object:
    return pickle.loads(raw)
