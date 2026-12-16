"""Medium-resolution menu artwork for ECS-selected title variants."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from avs_make import make_entry
from avs_types import EntryCollection


class ArtworkFallbackTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cwd = Path.cwd()
        os.chdir(tmp.name)
        self.addCleanup(os.chdir, cwd)
        Path("data/img/qr").mkdir(parents=True)
        self.entry = {
            "id": "game--example512k--example",
            "_ecs_family": "game--example--example",
            "title": "Example 512K",
            "title_short": "Example 512K",
            "category": "Game",
            "hardware": "OCS",
            "language": "English",
            "archive_path": "game/Example512K.lha",
            "slave_path": "Example/Example512K.Slave",
        }

    def image(self, entry_id, suffix=".iff"):
        root = Path("data/img/qr" if suffix == "-qr.iff" else "data/img")
        # Menu generation copies artwork without decoding it, so distinct markers
        # identify the selected source without adding binary IFF fixtures.
        content = (entry_id + suffix).encode()
        (root / (entry_id + suffix)).write_bytes(content)
        return content

    def menu_images(self):
        self.collection = EntryCollection()
        self.collection.by_id[self.entry["id"]] = self.entry
        self.base = Path(make_entry(self.collection, "AVS", self.entry, "AVS/Games.avs"))
        return {path.name[len(self.base.name):]: path.read_bytes()
                for path in self.base.parent.glob(self.base.name + "*.iff")}

    def test_variant_base_preview_takes_precedence(self):
        own = self.image(self.entry["id"])
        self.image(self.entry["_ecs_family"], "-3.iff")
        self.assertEqual(self.menu_images(), {".iff": own})

    def test_variant_numbered_preview_takes_precedence(self):
        own = self.image(self.entry["id"], "-3.iff")
        self.image(self.entry["_ecs_family"])
        self.image(self.entry["_ecs_family"], "-4.iff")
        self.assertEqual(self.menu_images(), {"-3.iff": own})

    def test_family_preview_preserves_selected_content(self):
        family = self.image(self.entry["_ecs_family"])
        original = self.entry.copy()
        self.assertEqual(self.menu_images(), {".iff": family})
        self.assertEqual(Path(str(self.base) + ".run").read_text(),
                         'execute "AVS:Run/Game/Example 512K (OCS)[en]"')
        self.assertEqual(self.collection.image_entries,
                         {"Games.avs/Example 512K": original["id"]})
        self.assertEqual(self.collection.by_id, {original["id"]: original})
        self.assertEqual(self.entry, original)

    def test_qr_only_variant_uses_family_gallery_and_qr(self):
        self.image(self.entry["id"], "-qr.iff")
        family = self.entry["_ecs_family"]
        slide = self.image(family, "-3.iff")
        qr = self.image(family, "-qr.iff")
        self.assertEqual(self.menu_images(), {"-3.iff": slide, "-QR.iff": qr})

    def test_missing_family_preserves_variant_qr(self):
        own_qr = self.image(self.entry["id"], "-qr.iff")
        self.assertEqual(self.menu_images(), {"-QR.iff": own_qr})

    def test_qr_only_family_preserves_variant_qr(self):
        own_qr = self.image(self.entry["id"], "-qr.iff")
        self.image(self.entry["_ecs_family"], "-qr.iff")
        self.assertEqual(self.menu_images(), {"-QR.iff": own_qr})

    def test_preferred_version_without_ecs_family_does_not_fallback(self):
        family = self.entry.pop("_ecs_family")
        self.entry["preferred_version"] = family
        self.image(family)
        self.assertEqual(self.menu_images(), {})

    def test_nsfw_placeholder_takes_precedence_over_family(self):
        self.entry["subcategory"] = "NSFW"
        placeholder = self.image("NSFW")
        self.image(self.entry["_ecs_family"])
        self.image(self.entry["_ecs_family"], "-qr.iff")
        self.assertEqual(self.menu_images(), {".iff": placeholder})


if __name__ == "__main__":
    unittest.main()
