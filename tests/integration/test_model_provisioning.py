"""L13. Only disposable keys, synthetic weights and an in-memory source."""

import hashlib
import io
import os
import subprocess
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from memory_curator_engine.operations import host
from memory_curator_engine.operations.models import (
    Model,
    Policy,
    Request,
    ensure_capability,
)


def openssl(*args, data=b""):
    return subprocess.run(
        ["/usr/bin/openssl", *args],
        input=data,
        capture_output=True,
        check=True,
        timeout=5,
        env={"LC_ALL": "C"},
    ).stdout


@unittest.skipUnless(
    host.supported(),
    "Supported native fixture",
)
class Contracts(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cache = self.root / "cache"
        self.cache.mkdir(mode=0o700)
        self.fd = os.open(self.cache, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.key = self.root / "test.pem"
        self.public = self.root / "test.pub"
        openssl(
            "genpkey",
            "-algorithm",
            "EC",
            "-pkeyopt",
            "ec_paramgen_curve:P-256",
            "-out",
            self.key,
        )
        openssl("pkey", "-in", self.key, "-pubout", "-out", self.public)
        self.signatures = {}
        self.body = b"synthetic MemoryCurator fixture"
        self.model = Model(
            "speech",
            "fixture",
            "r1",
            host.target(),
            "MIT",
            hashlib.sha256(self.body).hexdigest(),
            len(self.body),
            500,
            85,
            int(time.time()) + 300,
        )
        self.policy = Policy(
            host.target(),
            frozenset({"MIT"}),
            frozenset({self.model.identity}),
            1000,
            1000,
            0,
            offline=False,
            downloads=frozenset({self.model.identity}),
        )
        self.request = Request("speech", 80)
        self.fetch = Mock(side_effect=lambda _: io.BytesIO(self.body))
        self.catalog = (self.signed(self.model),)

    def signed(self, model):
        signature = openssl(
            "dgst", "-sha256", "-sign", self.key, data=model.signed_bytes()
        )
        path = self.root / f"sig-{len(self.signatures)}"
        path.write_bytes(signature)
        self.signatures[signature] = path
        return model, signature

    def verify(self, body, signature):
        try:
            openssl(
                "dgst",
                "-sha256",
                "-verify",
                self.public,
                "-signature",
                self.signatures[signature],
                data=body,
            )
        except (KeyError, subprocess.CalledProcessError):
            return False
        return True

    def resolve(self, **changes):
        kw = {
            "request": self.request,
            "catalog": self.catalog,
            "policy": self.policy,
            "cache_fd": self.fd,
            "verify": self.verify,
            "fetch": self.fetch,
        }
        return ensure_capability(**(kw | changes))

    def test_l13(self):
        self.assertEqual(list(self.cache.iterdir()), [])
        denied = replace(self.policy, downloads=frozenset())
        offline = replace(self.policy, offline=True)
        for p, reason in [
            (denied, "download_denied"),
            (offline, "offline_missing"),
            (replace(self.policy, licenses=frozenset()), "model_denied"),
            (replace(self.policy, approved=frozenset()), "model_denied"),
            (replace(self.policy, cache_bytes=1), "capacity_limit"),
            (replace(self.policy, memory_bytes=1), "capacity_limit"),
            (replace(self.policy, reserve_bytes=2**62), "storage_limit"),
        ]:
            with self.subTest(reason=reason):
                result = self.resolve(policy=p)
                self.assertEqual((result.status, result.reason), ("hold", reason))
        self.assertEqual(
            self.resolve(
                request=Request("speech", 80, False, True), policy=offline
            ).status,
            "first_cut",
        )
        self.assertEqual(
            self.resolve(
                request=Request("speech", 80, True, True), policy=offline
            ).status,
            "hold",
        )
        self.assertEqual(self.resolve(request=Request("other", 0)).status, "hold")
        self.fetch.assert_not_called()
        self.assertEqual(self.resolve().reason, "acquired")
        self.assertEqual(self.resolve(policy=offline).reason, "cache")
        self.assertEqual(self.resolve(policy=denied).reason, "cache")
        self.assertEqual(
            self.resolve(policy=replace(offline, licenses=frozenset())).status, "hold"
        )
        self.fetch.assert_called_once_with(self.model.sha256)
        self.assertEqual([p.name for p in self.cache.iterdir()], [self.model.sha256])

    def test_signed_preload_never_falls_through(self):
        kit = self.root / "kit"
        kit.mkdir()
        fd = os.open(kit, os.O_DIRECTORY | os.O_RDONLY)
        self.addCleanup(os.close, fd)
        self.assertEqual(self.resolve(preload_fd=fd).reason, "preload_missing")
        file = kit / self.model.sha256
        file.symlink_to(self.key)
        self.assertEqual(self.resolve(preload_fd=fd).status, "hold")
        file.unlink()
        file.write_bytes(self.body)
        self.assertEqual(
            self.resolve(
                preload_fd=fd, policy=replace(self.policy, offline=True)
            ).reason,
            "preload",
        )
        self.fetch.assert_not_called()

    def test_tamper_expiry_and_quality(self):
        altered = replace(self.model, quality=100)
        self.assertEqual(
            self.resolve(catalog=((altered, self.catalog[0][1]),)).reason,
            "invalid_descriptor",
        )
        for m in (
            replace(self.model, expires=1),
            replace(
                self.model, target=host.LINUX if host.target() == host.MAC else host.MAC
            ),
            replace(self.model, quality=79),
        ):
            pin = frozenset({m.identity})
            result = self.resolve(
                policy=replace(self.policy, approved=pin, downloads=pin),
                catalog=(self.signed(m),),
            )
            self.assertEqual(result.status, "hold")
        self.fetch.assert_not_called()
        for payload in (b"", self.body + b"!", b"x" * len(self.body)):
            self.assertEqual(
                self.resolve(fetch=lambda _, data=payload: io.BytesIO(data)).status,
                "hold",
            )
            self.assertEqual(list(self.cache.iterdir()), [])
        self.assertEqual(self.resolve().status, "ready")
        cached = self.cache / self.model.sha256
        cached.chmod(0o600)
        cached.write_bytes(b"x" * len(self.body))
        cached.chmod(0o400)
        self.assertEqual(self.resolve().reason, "model_integrity")
        self.fetch.assert_called_once()

    def test_concurrent_and_deterministic(self):
        alternate = replace(self.model, quality=81, revision="r2")
        pins = frozenset({self.model.identity, alternate.identity})
        p = replace(self.policy, approved=pins, downloads=pins)
        catalog = (self.signed(alternate), *self.catalog)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(
                pool.map(lambda _: self.resolve(policy=p, catalog=catalog), range(4))
            )
        self.assertTrue(all(result.model == self.model for result in results))
        self.assertEqual(sum(r.reason == "acquired" for r in results), 1)
        self.fetch.assert_called_once()

    def test_resource_pressure_selects_smaller_eligible_model(self):
        payload = b"small"
        small = replace(
            self.model,
            name="compact",
            quality=80,
            size=len(payload),
            sha256=hashlib.sha256(payload).hexdigest(),
        )
        pins = frozenset({self.model.identity, small.identity})
        catalog = (*self.catalog, self.signed(small))
        (self.cache / "occupied").write_bytes(b"existing")
        (self.cache / "occupied").chmod(0o400)
        policy = replace(
            self.policy, approved=pins, downloads=pins, cache_bytes=len(self.body)
        )
        source = Mock(return_value=io.BytesIO(payload))
        self.assertEqual(
            self.resolve(catalog=catalog, policy=policy, fetch=source).model, small
        )
        source.assert_called_once_with(small.sha256)

    def test_denied_grant_timeout_and_unsafe_directory(self):
        self.assertEqual(
            self.resolve(
                policy=replace(self.policy, downloads=self.model.identity)
            ).status,
            "hold",
        )
        self.fetch.assert_not_called()
        interrupted = Mock(side_effect=TimeoutError("private marker"))
        self.assertEqual(self.resolve(fetch=interrupted).reason, "model_io_failed")
        self.assertEqual(list(self.cache.iterdir()), [])
        self.cache.chmod(0o755)
        self.assertEqual(self.resolve().status, "hold")
        self.fetch.assert_not_called()
