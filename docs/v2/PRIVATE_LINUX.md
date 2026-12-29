# Private Linux studio

A trusted checkout runs the [MemoryCurator skill](../../.agents/skills/memory-curator/SKILL.md) and CLI without a web service, cloud account or project configuration. The [shared launcher](../../scripts/private_studio.py) selects the host lock and starts private services when needed. The [Mac entry point](PRIVATE_MAC.md) remains compatible.

![Host adapters and the shared production workflow](../V2_private_hosts.png)

[Edit the host diagram in draw.io](private_hosts.drawio)

## First run

Use a non-root account on x86-64 Ubuntu with glibc 2.35 or newer, Python 3.10+, curl, tar, OpenSSL, libseccomp2, procfs and a kernel with Landlock ABI 3 or newer enabled. Ubuntu 22.04 with an older kernel may need a kernel update. Use a private home with no group or public write access. Allow at least four available CPUs, 8 GiB RAM and 5 GiB free for setup. Rendering needs additional space. A full-length film can reserve over 40 GiB.

From the checkout, run the skill with your collection path or use the following command.

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/collection" --stage plan
```

The launcher downloads about 411 MB of pinned inputs on a fresh Linux installation. It verifies hashes, stages a private Python, PostgreSQL with pgvector, Temporal and media dependencies, and verifies the installed files on reuse. It leaves system services alone. For an offline first install, supply the Linux archive built from the same checkout and [input lock](../../deploy/local/locks/linux-x86_64.json).

```sh
/usr/bin/python3 -IB scripts/private_studio.py setup --archive "/path/to/probe.zip"
/usr/bin/python3 -IB scripts/private_studio.py doctor
```

The source doctor checks installation integrity. A verified result alone does not test a render or confer release approval. The packaged `local` commands have a separate lifecycle. Keep the original collection outside the checkout and studio.

## Create and review

1. Use the returned workspaces for editorial review. The skill examines the evidence and prepares the story and music decisions. Keep the same collection path and product scope throughout.
2. Repeat the command with `--stage review`. Inspect drafts, source references, audio coverage, chapter changes and output checks. Correct the original plan and repeat review as needed.
3. After review use `--stage deliver`. Use the returned edition paths. A first cut, missing authorized soundtrack, unresolved dialogue or failed quality gate can hold a product. Never mark it delivered manually.

Without a filter the coordinator schedules applicable albums, daily scored slideshows, reels, timeline, documentary and Time Capsule. For a smaller run use `--only reels --reel 1` or `--only timeline` on every stage. The [editing and audio rules](LONG_FORM.md) also apply on Linux.

## Privacy and recovery

- State and editions live under `~/.local/share/memory-curator/installation`. Linux stores generated database credentials as owner-only files under `state/credentials` with mode 0600. They are plaintext at rest. Protect the account and disk. A missing or unsafe secret causes a hold. Do not delete or replace it.
- The optional `transcribe` command quotes before spending. Only a separately approved scope and cap permit sending audio. Linux uses Secret Service through `/usr/bin/secret-tool` with attributes `service=MemoryCurator.OpenAI` and `account` equal to the Linux username. Without a working secret store keep production offline. Never put a key in the repository, command arguments or chat.
- Landlock restricts worker file access. Seccomp blocks socket creation and connection attempts. The application uses CPU encoding, local face detection and available cached models. Apple Vision OCR and VideoToolbox are Mac capabilities. Model absence does not authorize a paid fallback.
- For a busy installation, wait for the active command to finish. For insufficient capacity, free space outside the studio or narrow the scope. After interruption run the source doctor and repeat the same request. Identity mismatches, unknown receipts or unsafe storage require inspection. Never erase the cluster, bypass isolation or repeat an uncertain paid request.

## Development checks

![Native testing and recovery](../V2_linux_checks.png)

[Edit the testing diagram in draw.io](linux_checks.drawio) · [Actions workflow](../../.github/workflows/linux-studio.yml)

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
