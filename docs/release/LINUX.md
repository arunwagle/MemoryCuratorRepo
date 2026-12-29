# Linux development tests

[Release guide](README.md) · [Linux setup](../v2/PRIVATE_LINUX.md)

## Development checks

![Native testing and recovery](../V2_linux_checks.png)

[Edit the testing diagram in draw.io](../v2/linux_checks.drawio) · [Actions workflow](../../.github/workflows/linux-studio.yml)

| Phase | Evidence                                                                                                                      |
| ----- | ----------------------------------------------------------------------------------------------------------------------------- |
| L1    | Ubuntu 22.04 and 24.04 x86-64 jobs verify the pinned inputs and probe native tools.                                           |
| L2    | Host selection tests cover Apple Silicon, unsupported architectures and glibc limits.                                         |
| L3    | A clean home exercises offline installation, installed file verification and reuse.                                           |
| L4    | Private PostgreSQL, pgvector, migrations, Temporal and restart tests run on loopback.                                         |
| L5    | Permission, isolation, secret handling, cost and governance checks use disposable fixtures.                                   |
| L6    | CPU rendering and synthetic model tests exercise local paths without paid inference.                                          |
| L7    | CLI and staged source requests exercise the shared workflow. A two-day fixture exercises all six product families and replay. |
| L8    | Recovery tests interrupt delivery and exercise cancellation, storage exhaustion and timeouts.                                 |
| L9    | Compare the Ubuntu matrix with Mac regression tests. Keep [release qualification](R1_QUALIFICATION.md) independent.           |

The tests use generated media. They do not establish quality on personal footage, live paid-provider access, all Linux distributions, GPU acceleration or approval of a signed distribution.
