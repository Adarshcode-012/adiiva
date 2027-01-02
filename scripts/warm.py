import os
from pathlib import Path

from adiiva.models import load

if __name__ == "__main__":
    load(Path(os.environ["ADIIVA_MODELS"]), "all-MiniLM-L6-v2", True)
