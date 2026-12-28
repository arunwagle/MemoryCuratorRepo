"""Process-local pools issued only after coordinator verification."""

import os
import random
import time
from contextlib import contextmanager

from sqlalchemy import create_engine, exc
from sqlalchemy.pool import NullPool

from ..operations.credentials import CredentialHold, resolve_credential
from ..operations.postgres import configuration, connect_local
from ..operations.postgres_identity import Hold, Identity, digest, directory_id, process


def _binding(pg, ident, role):
    # Capture a single role and identity, never the coordinator or an admin DSN.
    data, record, exe = pg.data, pg.record, pg.exe
    broker, reference = pg.broker, pg._reference(role)
    helper = getattr(broker, "helper", None)
    pin = digest(helper) if helper else None
    secret = resolve_credential(broker, reference)
    pid = os.getpid()

    def verify():
        try:
            if (
                pid != os.getpid()
                or ident.phase != "ready"
                or Identity.load(record) != ident
                or directory_id(data) != ident.directory
                or configuration(data) != ident.config
                or (helper and digest(helper) != pin)
                or any(key.startswith("PG") for key in os.environ)
                or resolve_credential(broker, reference) != secret
            ):
                raise Hold("stale_database_binding")
            process(data, exe, ident)
        except (OSError, ValueError, CredentialHold, Hold):
            raise Hold("stale_database_binding") from None

    def connect():
        verify()
        return connect_local(
            data, ident, "memorycurator", role, secret, autocommit=False
        )

    return verify, connect


def _engine(connect, **options):
    return create_engine(
        "postgresql+psycopg://",
        creator=connect,
        hide_parameters=True,
        isolation_level="READ COMMITTED",
        **options,
    )


@contextmanager
def _migration(pg, ident):
    _, connect = _binding(pg, ident, "mc_app_migrator")
    engine = _engine(connect, poolclass=NullPool)
    try:
        with engine.begin() as db:
            db.exec_driver_sql("SET LOCAL ROLE mc_app_owner")
            db.exec_driver_sql("SELECT pg_advisory_xact_lock(76241008)")
            yield db
    finally:
        engine.dispose()


class Runtime:
    """Issue one per worker process. Drain in-flight work before replacing it."""

    def __init__(self, pg, ident):
        self._verify, connect = _binding(pg, ident, "mc_app_runtime")
        self._pid = os.getpid()
        self._closed = False
        self._engine = _engine(
            connect,
            pool_size=4,
            max_overflow=0,
            pool_timeout=5,
            pool_pre_ping=True,
            pool_reset_on_return="rollback",
        )

    def close(self):
        self._closed = True
        self._engine.dispose(close=self._pid == os.getpid())

    def _transaction(self, operation):
        """Only for replayable SQL. Never retry an ambiguous commit here."""
        for attempt in range(3):
            if self._closed:
                raise Hold("database_pool_retired")
            try:
                if self._pid != os.getpid():
                    raise Hold("stale_database_binding")
                with self._engine.begin() as db:
                    # The identity can change while waiting for a free slot.
                    if self._closed:
                        raise Hold("database_pool_retired")
                    self._verify()
                    return operation(db)
            except Hold as error:
                if str(error) == "stale_database_binding":
                    self.close()
                raise
            except exc.TimeoutError:
                raise Hold("database_busy") from None
            except exc.DBAPIError as error:
                if getattr(error.orig, "sqlstate", None) not in ("40001", "40P01"):
                    if error.connection_invalidated or isinstance(
                        error, exc.OperationalError
                    ):
                        self.close()
                    raise Hold("database_reconciliation_required") from None
                if attempt == 2:
                    raise Hold("database_retry_exhausted") from None
                time.sleep(random.uniform(0.01, 0.05) * (2**attempt))
