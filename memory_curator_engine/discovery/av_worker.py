"""Keep PyAV and OpenCV's competing FFmpeg libraries in separate macOS processes."""

import json
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

from ..operations.postgres_identity import Hold


@contextmanager
def session():
    """Reuse one interpreter per batch so Whisper loads only once."""
    with subprocess.Popen(
        [sys.executable, "-B", "-m", "memory_curator_engine.discovery.av_worker"],
        cwd=Path(__file__).resolve().parents[2],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    ) as child:

        def request(action, *args):
            child.stdin.write(json.dumps([action, *args]) + "\n")
            child.stdin.flush()
            line = child.stdout.readline()
            if not line:
                raise OSError("Media reader exited before returning a result")
            result = json.loads(line)
            if "hold" in result:
                raise Hold(result["hold"])
            if "error" in result:
                raise ValueError(result["error"])
            return result["value"]

        try:
            yield request
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()


def serve():
    from ..chronology import timeline
    from .index import local_speech
    from .vision import prepare_local

    transcribe = None
    for line in sys.stdin:
        action, *args = json.loads(line)
        try:
            if action == "timeline":
                root, names = args
                value = timeline(Path(root), [Path(root) / n for n in names])
            elif action == "prepare":
                value = prepare_local(*args)
            elif action == "speech":
                transcribe = local_speech(*args)
                value = None
            elif action == "transcribe" and transcribe is not None:
                value = transcribe(Path(args[0]), None)
            elif action == "check_movie":
                from ..studio.framing import scan_movie

                value = scan_movie(*args)
            else:
                raise ValueError("Unexpected media request")
        except Hold as exc:
            response = {"hold": str(exc)}
        except (ImportError, RuntimeError, OSError, ValueError) as exc:
            response = {"error": f"{type(exc).__name__}: {exc}"}
        else:
            response = {"value": value}
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    serve()
