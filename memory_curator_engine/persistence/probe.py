"""Replayable SQL effect for the R1 synthetic probe. No provider or file I/O."""

import hashlib
import json
import re
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text

from ..operations.postgres_identity import Hold
from .engine import Runtime


@dataclass(frozen=True)
class Reference:
    id: UUID
    size: int
    digest: str

    def fields(self):
        if (
            type(self.id) is not UUID
            or type(self.size) is not int
            or not 0 <= self.size < 2**63
            or type(self.digest) is not str
            or not re.fullmatch("[0-9a-f]{64}", self.digest)
        ):
            raise Hold("invalid_media_reference")
        return [self.id.hex, self.size, self.digest]


@dataclass(frozen=True)
class Probe:
    operation_id: UUID
    source: Reference
    render: Reference
    caption: str
    embedding: tuple[int, int, int]

    def parameters(self):
        if (
            type(self.operation_id) is not UUID
            or type(self.source) is not Reference
            or type(self.render) is not Reference
            or self.source.id == self.render.id
            or type(self.caption) is not str
            or not 1 <= len(self.caption) <= 160
            or not self.caption.isprintable()
            or type(self.embedding) is not tuple
            or len(self.embedding) != 3
            or any(type(x) is not int or abs(x) > 1000 for x in self.embedding)
        ):
            raise Hold("invalid_probe")
        source = self.source.fields()
        render = self.render.fields()
        return {
            "operation_id": self.operation_id,
            "input_digest": _digest(source),
            "result_digest": _digest([render, self.caption, self.embedding]),
            "source_id": self.source.id,
            "source_size": self.source.size,
            "source_digest": self.source.digest,
            "render_id": self.render.id,
            "render_size": self.render.size,
            "render_digest": self.render.digest,
            "caption": self.caption,
            "embedding": json.dumps(self.embedding),
        }


def _digest(value):
    return hashlib.sha256(
        json.dumps(["probe-v1", value], separators=(",", ":")).encode()
    ).hexdigest()


_INSERT = text("""INSERT INTO mc_probe.operations
    (operation_id,input_digest,result_digest,source_id,source_size,source_digest,
     render_id,render_size,render_digest,caption,embedding)
    VALUES (:operation_id,:input_digest,:result_digest,:source_id,:source_size,:source_digest,
     :render_id,:render_size,:render_digest,:caption,CAST(:embedding AS public.vector))
    ON CONFLICT (operation_id) DO NOTHING""")
_READ = text("""SELECT input_digest,result_digest,render_id,render_size,render_digest
    FROM mc_probe.operations WHERE operation_id=:operation_id""")


def _read(db, params):
    row = db.execute(_READ, params).one_or_none()
    if row is None:
        return None
    if row.input_digest != params["input_digest"]:
        raise Hold("operation_input_conflict")
    if row.result_digest != params["result_digest"]:
        raise Hold("operation_result_conflict")
    stored = Reference(row.render_id, row.render_size, row.render_digest)
    if stored != Reference(
        params["render_id"], params["render_size"], params["render_digest"]
    ):
        raise Hold("operation_result_conflict")
    return stored


def persist(runtime: Runtime, probe: Probe) -> Reference:
    params = probe.parameters()

    def write(db):
        db.execute(_INSERT, params)
        # Separate READ COMMITTED snapshot sees a concurrent winner after waiting.
        result = _read(db, params)
        if result is None:
            raise Hold("operation_missing")
        return result

    return runtime._transaction(write)


def reconcile(runtime: Runtime, probe: Probe) -> Reference:
    """After an uncertain commit, use a freshly verified runtime and the same ID."""
    params = probe.parameters()
    existing = runtime._transaction(lambda db: _read(db, params))
    return existing if existing is not None else persist(runtime, probe)


def search(runtime: Runtime, probe: Probe) -> tuple[UUID | None, UUID | None]:
    params = probe.parameters()

    def query(db):
        nearest = db.execute(
            text("""SELECT operation_id FROM mc_probe.operations
            ORDER BY embedding OPERATOR(public.<->) CAST(:embedding AS public.vector),
            operation_id LIMIT 1"""),
            params,
        ).scalar()
        match = db.execute(
            text("""SELECT operation_id FROM mc_probe.operations
            WHERE document @@ plainto_tsquery('simple',:caption)
            ORDER BY operation_id LIMIT 1"""),
            params,
        ).scalar()
        return nearest, match

    return runtime._transaction(query)
