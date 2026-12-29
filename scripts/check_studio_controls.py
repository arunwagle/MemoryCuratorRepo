"""Run studio logic checks without allowing media processes or network access."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def offline(event, args):
    if event in {
        "subprocess.Popen",
        "os.system",
        "socket.connect",
        "socket.getaddrinfo",
    }:
        raise RuntimeError("offline checks forbid network and subprocesses")


def main():
    sys.path[:0] = [str(ROOT), str(ROOT / "tests/integration")]
    sys.addaudithook(offline)
    loader = unittest.defaultTestLoader
    suite = loader.loadTestsFromNames(
        [
            "test_studio_controls",
            "test_requests",
            "test_private_boundaries",
            "test_advisory_models",
            "test_social_album.SocialAlbum.test_sampling_and_scope",
            "test_social_album.ScoredAlbum.test_daily_sampling",
            "test_reviewed_speech",
            "test_transcription",
            "test_studio_v2",
            "test_exclusions",
            "test_studio_contracts.Contracts.test_editorial",
            "test_studio_contracts.Contracts.test_qa",
        ]
    )
    for group in loader.loadTestsFromName("test_long_form"):
        for test in group:
            if test.id().split(".")[-1] not in {
                "test_edge_repair_preserves_exact_frames",
                "test_fallback_encoder",
            }:
                suite.addTest(test)
    result = unittest.TextTestRunner().run(suite)
    return not result.wasSuccessful() or bool(result.skipped)


if __name__ == "__main__":
    sys.exit(main())
