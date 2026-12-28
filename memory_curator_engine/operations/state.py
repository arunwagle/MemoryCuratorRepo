"""Read the canonical C05 journal without inferring activation or liveness."""

import json
import os
import re
import stat
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Journal:
    schema_version: int
    installation_id: str
    revision: int
    active_generation: str
    previous_generation: str
    candidate_generation: str
    phase: str
    artifact_sha256: str
    manifest_sha256: str
    release: int

    def validate(self):
        if (
            type(self.schema_version) is not int
            or self.schema_version != 1
            or any(
                type(x) is not int or not 0 < x < 2**63
                for x in (self.revision, self.release)
            )
            or self.phase not in ("preparing", "staging", "validating", "staged")
        ):
            raise ValueError("invalid_installation_state")
        ids = (self.installation_id, self.candidate_generation)
        for value in (*ids, self.active_generation, self.previous_generation):
            if not isinstance(value, str) or (
                value and not re.fullmatch("[0-9a-f]{32}", value)
            ):
                raise ValueError("invalid_identity")
        if not all(ids) or (self.previous_generation and not self.active_generation):
            raise ValueError("missing_identity")
        names = [
            x
            for x in (
                self.active_generation,
                self.previous_generation,
                self.candidate_generation,
            )
            if x
        ]
        if len(set(names)) != len(names):
            raise ValueError("conflicting_identity")
        for value in (self.artifact_sha256, self.manifest_sha256):
            if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
                raise ValueError("invalid_digest")


def check_private(info, *, directory=False):
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (
        not kind(info.st_mode)
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o077
        or (not directory and info.st_nlink != 1)
    ):
        raise ValueError("unsafe_installation_state")


def read_journal(directory_fd):
    check_private(os.fstat(directory_fd), directory=True)
    fd = os.open(
        "installation.json",
        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
        dir_fd=directory_fd,
    )
    with os.fdopen(fd, "rb") as stream:
        check_private(os.fstat(fd))
        raw = stream.read(8193)
    if len(raw) > 8192:
        raise ValueError("oversized_journal")
    try:
        record = Journal(**json.loads(raw))
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("invalid_installation_state") from exc
    record.validate()
    if json.dumps(asdict(record), separators=(",", ":")).encode() != raw:
        raise ValueError("noncanonical_journal")
    return record
