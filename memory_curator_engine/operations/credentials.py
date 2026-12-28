"""Database credential boundary. Only trusted setup code may supply the broker."""

import re
import secrets
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class CredentialHold(RuntimeError):
    pass


class Broker(Protocol):
    def add(self, reference: str, value: bytes) -> None: ...
    def get(self, reference: str) -> bytes: ...


@dataclass(frozen=True)
class Keychain:
    """Use the verified helper from the current generation, without a shell."""

    helper: Path

    def _call(self, action, reference, value=b""):
        if not self.helper.is_absolute() or self.helper.is_symlink():
            raise CredentialHold("credential_helper_unavailable")
        try:
            result = subprocess.run(
                [self.helper, action, reference],
                input=value,
                capture_output=True,
                timeout=5,
                env={"LC_ALL": "C"},
                check=True,
            )
        except (OSError, subprocess.SubprocessError):
            raise CredentialHold("credential_unavailable") from None
        return result.stdout

    def add(self, reference, value):
        self._call("add", reference, value)

    def get(self, reference):
        return self._call("get", reference)


def generate(broker, reference):
    # Never upsert. Loss of an existing credential requires intervention.
    broker.add(reference, secrets.token_hex(32).encode())


def resolve_credential(broker, reference):
    secret = broker.get(reference)
    if not isinstance(secret, bytes) or not re.fullmatch(rb"[0-9a-f]{64}", secret):
        raise CredentialHold("credential_unavailable")
    return secret
