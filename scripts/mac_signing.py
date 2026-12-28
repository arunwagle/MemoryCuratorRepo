"""Build-host signing boundary. No key material enters a kit or a CLI argument."""

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

# Mach-O and universal binaries in either byte order.
MAGICS = {
    bytes.fromhex(value)
    for value in (
        "feedface",
        "cefaedfe",
        "feedfacf",
        "cffaedfe",
        "cafebabe",
        "bebafeca",
        "cafebabf",
        "bfbafeca",
    )
}


def native(file):
    with file.open("rb") as stream:
        return stream.read(4) in MAGICS


@dataclass(frozen=True)
class DeveloperID:
    identity: str
    team: str

    def __post_init__(self):
        if not re.fullmatch("[a-fA-F0-9]{40}", self.identity) or not re.fullmatch(
            "[A-Z0-9]{10}", self.team
        ):
            raise ValueError("developer_id_required")

    def sign(self, path: Path):
        if path.is_symlink() or not path.is_file() or not native(path):
            raise ValueError("expected_native_binary")
        subprocess.run(
            [
                "/usr/bin/codesign",
                "--force",
                "--timestamp",
                "--options",
                "runtime",
                "--sign",
                self.identity,
                path,
            ],
            check=True,
            timeout=120,
            stdin=subprocess.DEVNULL,
        )
        # Verify the designated team and Developer ID Application leaf.
        requirement = (
            "anchor apple generic and certificate leaf[field.1.2.840.113635.100.6.1.13] exists "
            "and certificate 1[field.1.2.840.113635.100.6.2.6] exists "
            f'and certificate leaf[subject.OU] = "{self.team}"'
        )
        subprocess.run(
            [
                "/usr/bin/codesign",
                "--verify",
                "--strict",
                "--all-architectures",
                "-R=" + requirement,
                path,
            ],
            check=True,
            timeout=60,
            stdin=subprocess.DEVNULL,
        )


def signing_options(parser):
    parser.add_argument(
        "--identity",
        required=True,
        help="Approved Developer ID Application certificate fingerprint",
    )
    parser.add_argument("--team", required=True, help="Approved Apple team identifier")
