"""Persistent repair admission. Called under the installation lock."""

import json
import os
import time

from .postgres_identity import Hold, atomic, read


def begin(state, now=None):
    now = time.time() if now is None else now
    file = state / "repair.json"
    if os.path.lexists(file):
        until = json.loads(read(file))["until"]
        if now < until:
            raise Hold("repair_cooldown")
    atomic(file, json.dumps({"until": now + 120}).encode())


def recovered(state):
    atomic(state / "repair.json", b'{"until":0}')
