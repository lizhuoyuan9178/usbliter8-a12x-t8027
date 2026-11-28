import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class UF2ConversionTests(unittest.TestCase):
    def test_elf_to_uf2_reproduces_committed_hash(self):
        elf = ROOT / "firmware" / "usbliter8-rw-only.elf"
        expected = "925bbc125e5b35c446628afa9249b759baa557aee9dc1667f89b81b1322db0df"
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "rebuild.uf2"
            subprocess.run(
                [sys.executable, str(ROOT / "tools" / "elf_to_uf2.py"), str(elf), str(output)],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(hashlib.sha256(output.read_bytes()).hexdigest(), expected)


if __name__ == "__main__":
    unittest.main()
