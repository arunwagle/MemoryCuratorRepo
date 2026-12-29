# C08 · Application persistence

> Planning record. For what runs today, see the [private studio architecture](../v2/README.md).

[Accepted decisions](R1_LOCAL_FOUNDATIONS.md#accepted-application-persistence-decisions) · [Commit plan](R1_IMPLEMENTATION_PLAN.md)

C08 proves a synthetic application result can be committed once and retrieved after restart. Keep application migrations separate from Temporal. C10 demonstrates workflow recovery. R2 and R3 own business effects and paid request reconciliation. Linux remains unverified.

## Startup and ownership

![Application ownership and migration boundaries](../V2_r1_persistence.png)

[Edit the persistence diagram](../v2/r1_persistence.drawio)

1. The staged coordinator supplies the exact verified C04 manifest bytes to [prepare_application](../../memory_curator_engine/persistence/schema.py). C05 binds their SHA-256 to the installation journal. The release contract requires `Requires.ApplicationSchema` equal to `0001_probe` and entries under `Files` for `migrations/env.py` and `migrations/versions/0001_probe.py`. Check both independent code pins and manifest digests before executing a private copy. Reject extra scripts and unexpected heads. The person running the skill supplies no SQL configuration.
2. C07 verifies the cluster and pgvector. An unpooled migrator connects only to `memorycurator`, assumes the non-login owner within the transaction and takes a transaction-scoped advisory lock. A competing setup waits at most three seconds for that lock. The application never runs Alembic on Temporal.
3. [Alembic](../../memory_curator_engine/persistence/migrations/env.py) uses the caller's transaction. The [first revision](../../memory_curator_engine/persistence/migrations/versions/0001_probe.py) installs one synthetic result table in `mc_probe`. Only schema usage, select and insert go to the application role. An installation marker records the cluster, manifest, revision and catalog fingerprint before commit. After commit setup marks it ready. A pending marker permits retry after rollback or recognition of the matching committed schema. Missing initialized state, incompatible revisions and drift block startup. C15 owns upgrades.
4. Return a [runtime pool](../../memory_curator_engine/persistence/engine.py) after a restricted query succeeds. Release the installation lock before ordinary application transactions. Keep credentials out of URLs, SQL parameters out of error reports, and connections local to the worker process. Each pool has four slots, zero overflow, a five-second wait, pre-ping and rollback on return. These are development bounds. C11 and C12 must enforce aggregate admission across workers.
5. On planned shutdown stop intake, finish transactions, close pools, then request C07 smart shutdown. After unexpected loss, reject stale bindings and request a new verified pool. Never redirect to another database. C09 will supply the separate Temporal schema checks.

## One durable result per operation

![Replay, conflict and uncertain commit handling](../V2_r1_idempotency.png)

[Edit the replay diagram](../v2/r1_idempotency.drawio)

[Probe](../../memory_curator_engine/persistence/probe.py) validates the synthetic caption, three bounded integer coordinates and two media references before entering SQL. The input digest covers the original reference. The result digest covers the rendered reference, caption and vector. Each reference contains an opaque UUID, byte count and SHA-256. File reads, rendering, provider calls and hashing media stay outside the transaction. Callers retain the operation UUID across deliveries and assign a new one for an intentional revision.

PostgreSQL arbitrates simultaneous inserts through the primary key. A separate Read Committed statement sees the winning row. Matching digests return its persisted reference. Conflicting inputs or results raise a hold without changing the row. Only serialization failure and deadlock retry the complete SQL transaction, with jitter and three attempts total. After uncertain completion, reconnect and call `reconcile` with the original request. Only a missing row permits the same SQL insert again. This does not authorize repeating an external effect.

## Apple Silicon development evidence

[Offline lab](../../scripts/check_postgres.py) · [Storage tests](../../tests/integration/test_local_storage.py) · [SQL recovery tests](../../tests/integration/test_probe_recovery.py)

The lab verifies the C02 archive and uses disposable PostgreSQL 16.16 clusters with pgvector 0.6.2, synthetic credentials, a fixture manifest and a temporary installation journal. It exercises SQLAlchemy 2.1.10, Psycopg 3.3.11 and Alembic 1.20.1. The production signed bundle, real login Keychain, host reboot, Temporal history and release qualification remain separate milestones.

| Cases   | Required evidence                                                                                                                                  |
| ------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| S01–S04 | Fresh and repeated setup, competing migrator timeout, interrupted DDL rollback and recovery of a pending marker after commit                       |
| S05–S07 | Unknown or multiple revisions, extra scripts, modified bytes and wrong manifest refused                                                            |
| S08–S10 | Runtime DDL, version table access, role escalation and cross-store login denied                                                                    |
| S11–S16 | Atomic result, rollback, duplicate replay, twelve submissions from eight threads, input and result conflicts                                       |
| S17–S18 | Kill the writing backend before commit. Exit a separate process after commit before acknowledging. Confirm the stored result before reconciliation |
| S19–S23 | Planned stop after pool close, unexpected stop, occupied port, dead idle backends, bounded pool exhaustion and rollback on return                  |
| S24–S26 | Inject both retryable SQL states, enforce attempt limits, retire changed credentials and inspect sanitized failures                                |
| S27–S31 | Verify known vector and full-text matches, reference sizes and digests, binary rejection and unchanged original                                    |
| S32–S35 | Reopen with fresh engines, refuse missing initialized schema, run with external networking denied and rerun R0                                     |

L03 covers application storage. L14 and L17 have partial SQL evidence only. C10 must still demonstrate workflow recovery, and later qualification must inspect workflow payloads and the artifact manifest. Registry discovery alone cannot qualify a case.

**Local result.** All 20 integration tests passed on Apple Silicon with outbound access restricted to loopback. The 17 qualification tests passed. R0 passed 71 tests, 11 repeats and two decoded media smoke checks with no skips. A separate wheel build preserved all eight persistence package files byte for byte. Linux remains unverified.
