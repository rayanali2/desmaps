"""Record the checkout and kernel that a run actually tested."""

import hashlib
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KERNEL = ROOT / "city" / "kernel.py"


def stamp():
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    digest = hashlib.sha256(KERNEL.read_bytes()).hexdigest()
    return {"head": head, "kernel_sha256": digest, "kernel_path": str(KERNEL)}
