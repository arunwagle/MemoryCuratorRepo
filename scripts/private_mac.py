"""Compatibility command for existing Apple Silicon source installations."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from private_studio import entrypoint

if __name__ == "__main__":
    entrypoint()
