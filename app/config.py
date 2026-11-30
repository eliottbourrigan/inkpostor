import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("INKPOSTOR_DATA_DIR", "data"))
HOST = os.environ.get("INKPOSTOR_HOST", "127.0.0.1")
PORT = int(os.environ.get("INKPOSTOR_PORT", "8060"))
IDLE_MINUTES = int(os.environ.get("INKPOSTOR_IDLE_MINUTES", "15"))  # partie supprimée après ce délai sans action
