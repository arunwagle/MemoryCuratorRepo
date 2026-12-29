"""Fetch the Linux input lock into an isolated build cache and report native pins."""

import hashlib
import os
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from private_studio import fetch, load_lock, private


def main(cache):
    os.umask(0o077)
    private(cache)
    _, items = load_lock("linux-x86_64")
    for item in items:
        print(item["path"], flush=True)
        fetch(cache, item)
        if item["role"] == "temporal":
            with tarfile.open(cache / item["path"]) as bundle:
                for name in (
                    "temporal-server",
                    "temporal-sql-tool",
                    "config/development-postgres12.yaml",
                ):
                    with bundle.extractfile(name) as src:
                        print(
                            name,
                            hashlib.file_digest(src, "sha256").hexdigest(),
                            flush=True,
                        )


if __name__ == "__main__":
    main(Path(sys.argv[1]).absolute())
