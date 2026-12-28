"""C07 broker and configuration checks without accessing the login Keychain."""

import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from memory_curator_engine.operations.credentials import (
    CredentialHold,
    Keychain,
    generate,
    resolve_credential,
)
from memory_curator_engine.operations.postgres import settings
from memory_curator_engine.operations.postgres_roles import LOGINS, STORES


class Credentials(unittest.TestCase):
    @patch("memory_curator_engine.operations.credentials.subprocess.run")
    def test_protocol_uses_pipe_and_no_secret_in_arguments(self, run):
        broker = Keychain(Path("/private/fixture/keychain-helper"))
        ref = "a" * 32 + ".mc_app_runtime"
        generate(broker, ref)
        args, options = run.call_args
        secret = options["input"]
        self.assertEqual(len(secret), 64)
        self.assertNotIn(secret.decode(), str((args, options["env"])))
        self.assertEqual(args[0][1:], ["add", ref])
        run.return_value.stdout = secret
        self.assertEqual(resolve_credential(broker, ref), secret)
        self.assertEqual(run.call_args.args[0][1:], ["get", ref])
        self.assertEqual(run.call_args.kwargs["input"], b"")

    @patch("memory_curator_engine.operations.credentials.subprocess.run")
    def test_no_fallback(self, run):
        broker = Keychain(Path("/private/fixture/keychain-helper"))
        run.return_value.stdout = b""
        with self.assertRaises(CredentialHold):
            resolve_credential(broker, "test")
        run.side_effect = subprocess.CalledProcessError(
            3, ["helper"], stderr=b"private"
        )
        with self.assertRaises(CredentialHold) as error:
            broker.get("test")
        self.assertNotIn("private", str(error.exception))
        self.assertEqual(run.call_count, 2)

    def test_authentication_and_limits(self):
        path = Path(__file__).resolve().parents[2] / "deploy/local/postgres/pg_hba.conf"
        rules = [
            s.split()
            for s in path.read_text().splitlines()
            if s and not s.startswith("#")
        ]
        self.assertEqual(rules[0], ["local", "all", "all", "reject"])
        self.assertEqual(rules[-1], ["host", "all", "all", "all", "reject"])
        for record in rules[1:-1]:
            self.assertEqual(record[0], "hostssl")
            self.assertEqual(record[3:], ["127.0.0.1/32", "scram-sha-256"])
        self.assertEqual(
            {login for rule in rules[1:-1] for login in rule[2].split(",")}, set(LOGINS)
        )
        for db, prefix in STORES.items():
            self.assertIn(
                [db, prefix + "_migrator," + prefix + "_runtime"],
                [r[1:3] for r in rules],
            )
        self.assertIn(b"shared_buffers = '32MB'", settings(1024**3))
        self.assertIn(b"shared_buffers = '256MB'", settings(64 * 1024**3))
