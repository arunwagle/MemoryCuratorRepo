# MemoryCurator host probe

C03 adds a standalone, read-only development launcher for Apple Silicon. The [local lifecycle](../docs/release/IMPLEMENTATION_REVIEW.md) adds a signed setup and start handoff. Development builds deliberately have no release authority. See the [bootstrap decisions](../docs/plans/C03_BOOTSTRAP_REVIEW.md) for the installation sequence.

## Build and check on macOS arm64

Run from the repository root with Go 1.27.5 on the developer path. The host inspection package uses the standard library. The [C04 acquisition library](../docs/plans/C04_ACQUISITION.md) uses pinned Go modules. On a connected build host, populate the module cache first. Tests use a temporary loopback TLS listener. The [C05 installation suite](../docs/plans/C05_INSTALLATION.md) also uses a developer Python 3 interpreter for the descriptor handoff test. Staging itself runs in Go. The resulting executable requires neither Go nor Python.

```sh
cd bootstrap
export CGO_ENABLED=0 GOTOOLCHAIN=local GOWORK=off
go mod download
go mod verify
export GOPROXY=off
go test ./...
go vet ./...
go build -trimpath -buildvcs=false -o build/memory-curator ./cmd/memory-curator
./build/memory-curator probe --json
```

## Interpret the result

Both `probe` and `probe --json` emit a single schema version 1 JSON object. Read `status` and `reason_code` before using the target description. The probe never performs `next_action`.

| Exit | Meaning                                                            |
| ---- | ------------------------------------------------------------------ |
| 0    | A candidate matched the preliminary checks, or help was requested. |
| 1    | Could not write the report.                                        |
| 2    | Unsupported command or arguments.                                  |
| 3    | Blocked or unverified. Stop and inspect the reason.                |

The report includes OS, process and host architecture, translation, logical CPUs, memory, free disk, parent access and installation status. Unknown resource measurements can be null. Available memory estimates free plus inactive pages. macOS 14 is a proposed floor. The embedded catalog records the C02 lock digest and input bytes. Tests compare these values against the locks. Input size is a lower bound for disk checks. Extraction, upgrades and workload headroom need separate checks.

On macOS the probe checks metadata along `~/Library/Application Support/MemoryCurator/state/installation.json`. A nonempty private marker yields `present_unverified`. The probe never reads its contents. Incomplete or unsafe state blocks progress. It creates no files, binds no ports, reads no media and downloads nothing. A candidate result confers no installation or release authorization.

Linux x86-64 stays unverified. A synthetic test exercises that decision on macOS. Actual Linux execution and clean-host qualification remain outstanding.
