from dataclasses import replace

from test_local_storage import ClusterCase


class Contracts(ClusterCase):
    def test_l16(self):
        from memory_curator_engine.operations.compatibility import (
            Hold,
            activate,
            contract,
            preflight,
        )
        from memory_curator_engine.operations.postgres_identity import atomic

        journal = self.pg.journal
        preflight(self.root, journal)
        # No live marker can authorize a different release.
        atomic(self.root / "state/postgres.json", b"{}")
        with self.assertRaises(Hold):
            activate(self.root, journal)
        import json

        atomic(self.root / "state/active.json", json.dumps(contract(journal)).encode())
        with self.assertRaisesRegex(Hold, "incompatible"):
            preflight(self.root, replace(journal, release=2))
