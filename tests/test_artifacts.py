import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import verify_artifacts as artifacts  # noqa: E402


class ArtifactTests(unittest.TestCase):
    def test_committed_artifacts_match(self):
        errors, _warnings = artifacts.check_artifacts()
        self.assertEqual(errors, [])

    def test_rw_handler_is_174_bytes(self):
        data = artifacts.parse_c_array(ROOT / "resources" / "handler_t8027_rw.h")
        self.assertEqual(len(data), 174)
        self.assertEqual(
            artifacts.sha256(data),
            "a1ecdebff8ca99137a49460deaf6ea894683864f00bae2772e693bf665c571a9",
        )

    def test_legacy_handler_is_116_bytes(self):
        data = artifacts.parse_c_array(ROOT / "resources" / "handler_t8027.h")
        self.assertEqual(len(data), 116)

    def test_uf2_is_the_verified_image(self):
        data = (ROOT / "firmware" / "usbliter8-t8027-rw-only.uf2").read_bytes()
        self.assertEqual(len(data), 50688)
        self.assertEqual(
            artifacts.sha256(data),
            "925bbc125e5b35c446628afa9249b759baa557aee9dc1667f89b81b1322db0df",
        )

    def test_elf_contains_the_rw_handler_once(self):
        data = (ROOT / "firmware" / "usbliter8-rw-only.elf").read_bytes()
        handler = artifacts.parse_c_array(ROOT / "resources" / "handler_t8027_rw.h")
        self.assertEqual(data.find(handler), 25889)
        self.assertEqual(data.count(handler), 1)

    def test_uf2_block_map_is_contiguous(self):
        data = (ROOT / "firmware" / "usbliter8-t8027-rw-only.uf2").read_bytes()
        addresses = artifacts.uf2_block_addresses(data)
        self.assertEqual(addresses[0], 0x10000000)
        self.assertEqual(addresses[-1], 0x1000B638)
        self.assertEqual({b - a for a, b in zip(addresses, addresses[1:])}, {476})

    def test_uf2_handler_offset_and_count(self):
        data = (ROOT / "firmware" / "usbliter8-t8027-rw-only.uf2").read_bytes()
        handler = artifacts.parse_c_array(ROOT / "resources" / "handler_t8027_rw.h")
        image, _ = artifacts.parse_uf2(data)
        self.assertEqual(image.find(handler), 21793)
        self.assertEqual(image.count(handler), 1)

    def test_uf2_has_the_rp2350_family_id(self):
        data = (ROOT / "firmware" / "usbliter8-t8027-rw-only.uf2").read_bytes()
        self.assertEqual(artifacts.uf2_family_ids(data), {0xE48BFF59})

    def test_uf2_contains_the_rw_handler(self):
        rw = artifacts.parse_c_array(ROOT / "resources" / "handler_t8027_rw.h")
        uf2 = (ROOT / "firmware" / "usbliter8-t8027-rw-only.uf2").read_bytes()
        image, blocks = artifacts.parse_uf2(uf2)
        self.assertEqual(blocks, 99)
        self.assertEqual(image.count(rw), 1)

    def test_descriptor_template_limitation_is_visible(self):
        # Do not fail the build for this: it is the documented PWND risk.
        _errors, warnings = artifacts.check_artifacts()
        self.assertTrue(any("descriptors_t8027" in warning for warning in warnings))


if __name__ == "__main__":
    unittest.main()
