"""The encrypted backup, made and restored with the same script the workflow uses."""
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".github" / "scripts" / "backup-crypt.sh"
LONG = "a long enough 'pass $phrase'"


class BackupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        self.data = os.urandom(100_000)
        (self.dir / "a.db").write_bytes(self.data)

    def crypt(self, mode, source, target, passphrase=LONG):
        return subprocess.run([str(SCRIPT), mode, source, target], cwd=self.dir, capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"], "DB_BACKUP_PASSPHRASE": passphrase})

    def test_round_trip(self):
        self.assertEqual(self.crypt("encrypt", "a.db", "a.enc").returncode, 0)
        self.assertNotIn(self.data[:32], (self.dir / "a.enc").read_bytes())
        self.assertEqual(self.crypt("decrypt", "a.enc", "b.db").returncode, 0)
        self.assertEqual((self.dir / "b.db").read_bytes(), self.data)

    def test_wrong_passphrase_leaves_the_database_alone(self):
        self.crypt("encrypt", "a.db", "a.enc")
        (self.dir / "a.enc").write_bytes((self.dir / "a.enc").read_bytes()[:-8])  # cut off: always fails
        (self.dir / "b.db").write_bytes(b"good")
        self.assertNotEqual(self.crypt("decrypt", "a.enc", "b.db", LONG + "x").returncode, 0)
        self.assertEqual((self.dir / "b.db").read_bytes(), b"good")
        self.assertFalse((self.dir / "b.db.part").exists())

    def test_short_passphrase_is_refused(self):
        res = self.crypt("encrypt", "a.db", "a.enc", "short")
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn("short\n", res.stdout)
        self.assertFalse((self.dir / "a.enc").exists())

    def test_nothing_else_calls_openssl(self):
        """Backup and restore must use the same settings, so only the script has them."""
        files = [p for p in (ROOT / ".github").rglob("*") if p.is_file() and p != SCRIPT]
        self.assertEqual([p.name for p in files if "openssl" in p.read_text()], [])


if __name__ == "__main__":
    unittest.main()
