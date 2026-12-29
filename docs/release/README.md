# Release guide

[Documentation](../README.md) · [V2 architecture](../v2/README.md) · [Contributor setup](../../CONTRIBUTING.md)

This section is for maintainers preparing a software release. Creating a private media edition needs no release signing or publication credentials.

## Check a candidate

| Step                      | Evidence to review                                                                                                                                                                                                                                                                      |
| ------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1. Identify the candidate | Record the commit, dependency locks, host targets and fixture versions. Start with the [release checklist](OPEN_SOURCE_CHECKLIST.md).                                                                                                                                                   |
| 2. Check compatibility    | Compare [R0 results](R0_BASELINE.md) against the [regression contract](../v2/01-baseline.md). Check [CI](../../.github/workflows/ci.yml) and the [Linux studio workflow](../../.github/workflows/linux-studio.yml). A cancelled or skipped required job leaves verification incomplete. |
| 3. Exercise the studio    | Review [Linux checks](LINUX.md) and the [implementation evidence](IMPLEMENTATION_REVIEW.md). Verify restart, interrupted delivery and [recovery](05-release.md) with disposable inputs.                                                                                                 |
| 4. Qualify the build      | Follow [R1 qualification](R1_QUALIFICATION.md). Independently verified evidence must match the exact candidate and required targets. A passing development workflow alone cannot authorize distribution.                                                                                |
| 5. Decide and record      | Document reviewer, results and unresolved issues. Follow the [Mac distribution procedure](MAC_RELEASE.md) for a distributed Mac build. Publication requires a separate maintainer decision.                                                                                             |

## Reading the evidence

The R0 and R1 documents define specific acceptance cases. The implementation review records observations from particular builds. For current results, check the run attached to the candidate commit in [GitHub Actions](https://github.com/arunwagle/MemoryCuratorRepo/actions).
