import hashlib
import tempfile
import unittest
from pathlib import Path

import cv2

from memory_curator_engine.common.config import ConfigError, load_config
from memory_curator_engine.common.paths import BUNDLED_YUNET, face_model_path
from memory_curator_engine.common.reset import run_reset


class ReleaseChecks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "trip/photos/view.jpg"
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(b"original")

    def test_bundled_model(self):
        self.assertEqual(
            hashlib.sha256(BUNDLED_YUNET.read_bytes()).hexdigest(),
            "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        )
        self.assertIsNotNone(
            cv2.FaceDetectorYN_create(str(BUNDLED_YUNET), "", (320, 320))
        )
        self.assertEqual(
            face_model_path(self.root, "models/" + BUNDLED_YUNET.name), BUNDLED_YUNET
        )
        self.assertEqual(
            face_model_path(self.root, "custom.onnx"), self.root / "custom.onnx"
        )

    def test_invalid_yaml_is_a_configuration_error(self):
        config = self.root / "bad.yaml"
        config.write_text("key: [")
        with self.assertRaisesRegex(ConfigError, "Invalid YAML"):
            load_config(config)

    def test_reset_rejects_originals_and_protected_roots(self):
        (self.root / "link").symlink_to(self.source.parent, target_is_directory=True)
        for folder in (
            ".",
            "..",
            "trip",
            "trip/photos",
            "trip/photos/subfolder",
            "link",
            ".git",
            ".hikes",
            "trip/MemoryCurator Output",
        ):
            config = {
                "project": {"curated_root": folder},
                "inventory": {"input_dir": "trip/photos"},
            }
            with self.subTest(folder=folder), self.assertRaises(ValueError):
                run_reset(config, self.root, execute=True)
            self.assertEqual(self.source.read_bytes(), b"original")

    def test_reset_checks_disabled_inputs_and_legacy_paths(self):
        config = {
            "inventory": {
                "media_sets": {
                    "photos": {
                        "enabled": False,
                        "input_dir": "trip/photos",
                        "output_csv": "out.csv",
                    }
                }
            },
            "duplicate_detection": {"review_dir": "trip/photos"},
        }
        with self.assertRaisesRegex(ValueError, "overlaps source"):
            run_reset(config, self.root, execute=True)

    def test_reset_preview_and_generated_files_only(self):
        report = self.root / "MemoryCurator/report.csv"
        report.parent.mkdir()
        report.write_text("generated")
        self.assertTrue(run_reset({}, self.root).dry_run)
        self.assertTrue(report.exists())
        self.assertEqual(
            run_reset({}, self.root, execute=True).removed_generated_file_count, 1
        )
        self.assertFalse(report.exists())
        self.assertTrue(self.source.exists())

    def test_reset_blocks_conflicting_legacy_destinations(self):
        roots = ["old-copies", "old-picks"]
        for name in roots:
            path = self.root / name / "set" / "same.jpg"
            path.parent.mkdir(parents=True)
            path.write_text(name)
        config = {
            "duplicate_detection": {"review_dir": roots[0]},
            "quality_scoring": {"selected_dir": roots[1]},
        }
        with self.assertRaisesRegex(ValueError, "same path"):
            run_reset(config, self.root, execute=True)
        for name in roots:
            self.assertEqual((self.root / name / "set/same.jpg").read_text(), name)

    def test_trip_as_explicit_input_protects_subfolders(self):
        config = {
            "inventory": {"input_dir": "trip"},
            "project": {"trip_root": "trip", "workflow_root": "trip/photos"},
        }
        with self.assertRaisesRegex(ValueError, "overlaps source"):
            run_reset(config, self.root, execute=True)
        self.assertTrue(self.source.exists())
