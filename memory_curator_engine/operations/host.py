"""Target selection shared by the source launcher and native service adapters."""

import platform
from pathlib import Path

MAC = "macos-arm64"
LINUX = "linux-x86_64"


def target():
    return {("Darwin", "arm64"): MAC, ("Linux", "x86_64"): LINUX}.get(
        (platform.system(), platform.machine())
    )


def supported():
    if target() == MAC:
        return int(platform.mac_ver()[0].split(".")[0]) >= 14
    if target() == LINUX:
        name, version = platform.libc_ver()
        return name == "glibc" and tuple(map(int, version.split(".")[:2])) >= (2, 35)
    return False


def studio_home(home: Path):
    if target() == MAC:
        return home / "Library/Application Support/MemoryCurator Source"
    if target() == LINUX:
        return home / ".local/share/memory-curator"
    raise ValueError("unsupported_platform")
