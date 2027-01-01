"""Download and validate local inference files before starting the worker."""

import os
from pathlib import Path

from adiiva.models import MODELS, load

if __name__ == "__main__":
    root = Path(os.getenv("ADIIVA_MODELS", ".local/models"))
    for name in MODELS:
        load(root, name, True)
        print(name, "verified")
