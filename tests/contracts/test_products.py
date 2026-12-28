"""C07–C08. Exercise scoped media builders on a mixed collection."""

from zipfile import ZipFile

from .compare import hashes, read
from .fixtures import make_video
from .harness import LocalCase


class ProductContracts(LocalCase):
    def test_scoped_video_and_capsule(self):
        clip = make_video(self.trip, audio=True)
        (self.trip / "bad.mp4").touch()
        (self.trip / "alias.mp4").symlink_to(clip)
        originals = hashes(self.trip)
        output = self.trip / "MemoryCurator Output"
        prior = {}
        for i, scope in enumerate(("reels", "documentary", "timeline", "capsule"), 1):
            with self.subTest(scope=scope):
                work = self.plan(scope)
                rows = read(work / "selection.json")["sources"]
                self.assertNotIn("alias.mp4", rows)
                self.assertEqual(rows["bad.mp4"]["status"], "unreadable")
                self.assertIn(clip.name, rows)
                self.assertEqual("A/01.jpg" in rows, scope == "capsule")
                self.invoke("create", self.trip, "--only", scope, "--stage", "review")
                self.assertEqual(hashes(output), prior)
                draft = read(work / "review-draft.json")["files"]
                self.assertEqual(len(draft), 1)
                name, item = next(iter(draft.items()))
                if scope == "reels":
                    self.assertRegex(name, r"^01 - .+\.mp4$")
                else:
                    self.assertEqual(
                        name,
                        {
                            "documentary": "Documentary.mp4",
                            "timeline": "Timeline.mp4",
                            "capsule": "Time Capsule.zip",
                        }[scope],
                    )
                path = (work / item["path"]).resolve()
                self.assertTrue(path.is_relative_to(work))
                if scope == "capsule":
                    with ZipFile(path) as archive:
                        self.assertIsNone(archive.testzip())
                else:
                    self.assertEqual(item["priority"], 0)
                    self.assertTrue((path.parent / "sanitation/scan.json").exists())
                self.invoke("create", self.trip, "--only", scope, "--stage", "deliver")
                prior[f"Edition {i:02d}/{name}"] = item["sha256"]
                self.assertEqual(hashes(output), prior)
                self.assertEqual(hashes(self.trip, exclude_output=True), originals)
