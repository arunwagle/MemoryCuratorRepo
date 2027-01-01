import unittest
from pathlib import Path
from unittest.mock import patch

from memory_curator_engine.operations import host


class Targets(unittest.TestCase):
    def test_selection(self):
        home = Path("/home/test")
        with patch.object(host, "platform") as info:
            info.system.return_value = "Darwin"
            info.machine.return_value = "arm64"
            info.mac_ver.return_value = ("14.0",)
            self.assertTrue(host.supported())
            self.assertEqual(
                host.studio_home(home),
                home / "Library/Application Support/MemoryCurator Source",
            )
            info.system.return_value = "Linux"
            self.assertFalse(host.supported())
            info.machine.return_value = "x86_64"
            for libc, result in [
                (("glibc", "2.35"), True),
                (("glibc", "2.43"), True),  # Ubuntu 26.04
                (("glibc", "2.34"), False),
                (("musl", "1.2"), False),
            ]:
                info.libc_ver.return_value = libc
                self.assertEqual(host.supported(), result)
            self.assertEqual(
                host.studio_home(home), home / ".local/share/memory-curator"
            )
