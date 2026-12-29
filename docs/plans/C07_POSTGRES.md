# C07 · Private PostgreSQL

> Planning record. For what runs today, see the [private studio architecture](../v2/README.md).

[Accepted decisions](R1_LOCAL_FOUNDATIONS.md#accepted-postgresql-decisions) · [Commit plan](R1_IMPLEMENTATION_PLAN.md)

One local cluster owns three isolated databases. C07 owns initialization, credentials, connection identity, extensions and safe restart. Application migrations belong to C08, Temporal schemas to C09 and coordinated shutdown to C12. Linux execution remains unverified.

## First use

![Managed PostgreSQL lifecycle](../V2_r1_postgres.png)

[Editable lifecycle](../v2/r1_postgres.drawio) · [Store diagram](../V2_r1_stores.png) · [Editable stores](../v2/r1_stores.drawio)

The [Postgres manager](../../memory_curator_engine/operations/postgres.py) is internal. C14 will connect the CLI and skill. The intended user supplies no path, database name, password, port or configuration file. No other PostgreSQL installation is discovered or adopted.

1. Under the [C05 coordinator lease](../../memory_curator_engine/operations/locking.py), match the installation, generation marker, journal revision and managed tree. C05 owns signed file verification. Use only absolute paths to the staged binaries. The manager checks tool identity and restricts the server version. Reject a different thread, process, lock file or journal.
2. A fresh installation requires no prior cluster record, active generation, data root or known service state. Create a private empty directory and persist the initializing phase before generating credentials. A partial initialization requires review. Never infer fresh state from a missing database. C16 extends loss detection.
3. Initialize PostgreSQL in UTF-8 with C locale and data checksums. Pass the initial secret through a pipe. Keep fsync, synchronous commit, full page writes and WAL enabled. Generate local configuration and a dedicated self-signed loopback certificate. Record the system identifier from the offline control file and bind configuration and directory identities to this installation.
4. Select an available IPv4 loopback port, preferring the stored port. Retry only bounded bind conflicts with no pidfile. Authenticate the actual server and persist the verified endpoint. The server uses no shared Unix socket. [Connection rules](../../deploy/local/postgres/pg_hba.conf) require TLS and SCRAM-SHA-256 for explicit role and database pairs. All other connections are denied. The local client pins the certificate, verifies the IP and requires channel binding.
5. Reconcile the fixed store inventory only during provisioning. On repeat setup, recheck identity, grants, extensions and logins. Hold unexpected drift. A successful database probe authorizes no media work or overall activation.

| Location beneath the per-user root | Purpose                                                                                                                   |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `runtimes/<candidate>/postgres/`   | Verified server, administration tools, libraries, extension files, Keychain helper and templates                          |
| `data/postgres/cluster/`           | Persistent PostgreSQL storage, WAL, private server configuration, TLS certificate and private key                         |
| `state/postgres.json`              | Versioned installation, generation, data directory, system ID, configuration digest, phase, endpoint and process identity |
| macOS Keychain                     | Seven distinct installation-scoped credentials. Only opaque references cross the credential boundary.                     |

The initial storage check reserves 512 MiB of free space. Shared buffers scale with physical memory between 32 and 256 MiB. Forty connections include four reserved administrative slots. Limit each runtime login to eight and each migration login to two. These are development settings pending C11 measurement with workers and Temporal. No model, cloud provider or paid operation is required.

## Permissions and credentials

The [role reconciler](../../memory_curator_engine/operations/postgres_roles.py) uses a controlled bootstrap superuser for short administrative connections. It does not supply those credentials to workers. Each prefix below has a non-login owner, a migration login that explicitly assumes the owner role and a limited runtime login. Remove public connect, temporary-object and schema creation privileges. Restrict future owner-created table and sequence access through default privileges.

| Store                 | Role prefix     | Extension and migration ownership                                                 |
| --------------------- | --------------- | --------------------------------------------------------------------------------- |
| `memorycurator`       | `mc_app`        | Bootstrap installs vector 0.6.2. C08 owns Alembic and tests built-in text search. |
| `temporal`            | `mc_temporal`   | C09 uses the matching Temporal persistence tools.                                 |
| `temporal_visibility` | `mc_visibility` | Bootstrap installs btree_gin 1.3. C09 owns visibility schemas.                    |

The [broker](../../memory_curator_engine/operations/credentials.py) generates independent random secrets. The [Swift helper](../../deploy/local/postgres/Keychain.swift) uses non-synchronizing generic password items, refuses interactive authentication and supports add and scoped retrieval only. Secrets travel through pipes. Missing or inaccessible credentials stop the operation without resetting existing passwords. SQL role creation receives SCRAM verifiers. No agent has a general SQL or credential interface.

The fixture compiled the helper with warnings treated as errors. Broker tests exercise argument isolation and error handling using test doubles. Real database runs use an in-memory vault. No login Keychain entry is created. Stable signing identity, Keychain access across upgrades, certificate renewal before the 365-day expiry and operation with a locked user session remain release checks. Database permissions cannot isolate arbitrary code executing as the same macOS user.

## Restart and failure boundaries

The [identity checks](../../memory_curator_engine/operations/postgres_identity.py) compare the private data directory device and inode, PostgreSQL major version, checksums, offline cluster ID and configuration digest before startup. Before reuse and stop, match the pidfile with macOS process owner, executable and process birth time. Check the authenticated system identifier, server start, port, storage path and durability settings. Never remove an unknown pidfile or take over a foreign listener.

A stopped cluster may restart using the same compatible generation. A different generation requires compatibility work in C15. Interrupted provisioning may resume against the same known cluster. Unknown initialization, a missing credential, incompatible version or conflicting identity results in a hold. C07 uses smart shutdown after the caller drains clients. C12 owns coordinated drain, repair cooldowns and overall readiness. No automatic downgrade, backup or disaster recovery path is introduced.

## Apple Silicon development evidence

Run the [isolated lab](../../scripts/check_postgres.py) on a development Mac with the C02 macOS archive and Swift compiler. From the repository root, supply the path to the verified test archive as the sole argument.

```sh
python scripts/check_postgres.py /path/to/build-mac5/probe.zip
```

The runner verifies the archive against the reviewed [Apple Silicon lock](../../deploy/local/locks/macos-arm64.json), uses bundled Python and psycopg, builds the helper and runs [disposable database tests](../../tests/integration/test_local_storage.py). This developer command is separate from the planned zero-configuration user path. The shared-memory test requires a permitted host. The final run used a macOS sandbox denying outbound network connections except loopback.

**Packaging finding.** The pinned PostgreSQL 16.16 archive lacks pg_controldata. The lab extracts the PostgreSQL 16.2 control tool from the separately pinned pgserver wheel already used for vector. Offline checks matched live cluster IDs in the fixture. Qualify matching tool versions, native libraries, extension provenance and redistribution rights before shipping. The lab uses a synthetic C05 journal and generation marker. A full signed installation still requires clean-host qualification.

| Cases   | Observations                                                                                                                                                                                                                                                                                                                   |
| ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| P01–P05 | Fresh initialization and repeat setup in temporary paths with spaces. Ordinary user, absolute private executables and no system PostgreSQL dependency.                                                                                                                                                                         |
| P06–P08 | A second private PostgreSQL stayed independent. An occupied port forced a new verified endpoint. A competing coordinator could not enter setup.                                                                                                                                                                                |
| P09–P14 | Anonymous, incorrect password and non-TLS connections failed. All six cross-store runtime combinations failed. DDL, temporary tables and role escalation were denied in all stores. An unexpected grant blocked reuse.                                                                                                         |
| P15–P17 | Checked generated credentials against state, configuration and server options. [Broker and configuration tests](../../tests/qualification/test_postgres_credentials.py) check pipe handling, denial and role-specific rules. Missing credentials blocked setup. Seven distinct secrets and three managed stores were verified. |
| P18–P20 | Vector distance, text match and visibility index extension checks passed.                                                                                                                                                                                                                                                      |
| P21–P23 | A sentinel survived clean restart. Two committed rows survived a test-only immediate shutdown and subsequent recovery. Interrupted provisioning resumed. Interrupted initial credential creation held without reset.                                                                                                           |
| P24–P27 | Forged PID, start time, process birth, system ID, directory and executable records were rejected. Missing storage and a simulated major mismatch did not trigger initialization.                                                                                                                                               |
| P28–P30 | Five lab tests passed with external connections denied. Low space was injected. Seventeen qualification checks, ten C06 tests, the Go-to-Python lock transfer, 71 R0 tests, 11 repeats and both smoke runs passed.                                                                                                             |

These are development results. L02 and L03 still require downstream lifecycle, migration replay and service integration evidence. Linux execution remains unverified.
