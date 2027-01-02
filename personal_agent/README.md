# MemoryCurator for Personal Agent Runtime

This optional trusted package owns the mobile app, prompt examples, speech input, collection and sample handling, studio installation, cost forecasts, request mapping and receipt validation. The CLI and Codex workflow remain independent. Give the host installer the path to this directory with `--app`. The server uses the exact engine commit from app.json. Keep it aligned with the host Ubuntu integration workflow.

## Asking for work

Select a collection, type a request or tap **Speak & send**. A final English phrase submits once. Cancel during listening to discard the phrase. Some browsers use a remote speech service. Use typing for private text or keyboard dictation when Web Speech is unavailable. The app sends only text to the runtime.

| Example                                               | Studio action                                |
| ----------------------------------------------------- | -------------------------------------------- |
| Create a photo album / Make a complete photo album    | Highlights / complete PDF                    |
| Create an album bundle                                | All album outputs                            |
| Make a floating photo slideshow                       | Slideshows                                   |
| Create a chronological video / Make a documentary     | Timeline / documentary                       |
| Create a searchable archive                           | Time capsule                                 |
| Create a reel / Make Instagram reels                  | One recipe / reel set                        |
| Make a portrait reel of waterfalls                    | Focused plan for editorial review            |
| Create all products                                   | All applicable products                      |
| Estimate a documentary                                | Offline quote only                           |
| Re-render a photo album                               | Repeat the scope with the re-render forecast |
| What did my last run cost? / Show monthly token usage | Measured usage when available                |

The app uses the engine's English product grammar. Request one product at a time or the explicit full scope. Use the budget field for lower limits. A single whole-run forecast compares the planning allowance against the chosen limit (default $10). Approve the displayed increase or cancel. The studio checks the exact quote again. No approval grants upload authority, publication or paid API access. Estimates are standard API equivalents. Missing measured usage remains unknown.

Held plans, editing, evidence checks, audio transcription, preferences, final human review and maintenance remain host workflows. The web app never fabricates review evidence. Only verified delivered files are copied to the phone's results list. After changing this package, back up the installed version and restart the host service with the updated package.

## Portable studio

The default Linux dependency requires AVX2. A recovered host can instead use a separately provisioned studio under `~/.local/share/personal-agent-runtime/portable-home`. Only MemoryCurator receives this alternate home. The dashboard keeps its original jobs, sessions and collections. The original studio under `~/.local/share/memory-curator` remains separate. Back up both. The two studios do not share engine history.

Setup and jobs check the owner-only directory and the pinned module digest in `adapter.PORTABLE_VECTOR`. An incomplete portable home stops processing. For manual doctor checks, use the portable home as HOME for the launcher process only. Normal setup does not build this variant automatically.

### Rebuilding the tested module

The Ubuntu 26.04 build used GCC 15.2.0-16ubuntu1, [pgvector v0.6.2](https://codeload.github.com/pgvector/pgvector/tar.gz/refs/tags/v0.6.2) with SHA-256 `a11cc249a9f3f3d7b13069a1696f2915ac28991a72d7ba4e2bcfdceddbaeae49`, and headers from the pgserver 0.1.4 wheel verified against the engine Linux lock. Extract the wheel into `wheel` alongside the verified source in a private build directory.

```sh
x86_64-linux-gnu-gcc-15 -std=gnu17 -march=x86-64 -mtune=generic \
  -fPIC -shared -O2 -fno-strict-aliasing -fwrapv \
  -Iwheel/pgserver/pginstall/include/postgresql/server \
  -o vector.so pgvector-0.6.2/src/*.c -lm
sha256sum vector.so
```

Compare the module digest with `adapter.PORTABLE_VECTOR`. Stop on mismatch. In a disposable copy of the pinned builder, supply the read-only module as the source for only `postgres/lib/postgresql/vector.so` in `scripts/private_studio.py` during `stage()`, before copying and hashing the inventory. Run setup with a fresh private home. The builder generates the manifest and generation marker from the actual files. Never patch an existing installation or edit a manifest. Verify with the original unmodified launcher and the same private home before activating it. Preserve the old installation for recovery.
