"""Updates nur von signierten Releases (#88): die Pruefung aus install_pi.sh.

Zieht `signatur_pruefen` aus dem Skript und laesst es gegen ein echtes
Repo mit SSH-signiertem Tag laufen. Lauf: `python3 -m unittest discover -s tests -v`
"""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
SKRIPT = (WURZEL / "install_pi.sh").read_text(encoding="utf-8")
FUNKTION = re.search(r"signatur_pruefen\(\) \{.*?\n\}\n", SKRIPT, re.S).group(0)


def sh(cwd, *a):
    return subprocess.run(a, cwd=cwd, capture_output=True, text=True)


@unittest.skipUnless(shutil.which("ssh-keygen") and shutil.which("git"), "ssh-keygen/git fehlt")
class Signatur(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.p = Path(self.d.name)
        for n in ("a", "b"):
            sh(self.p, "ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(self.p / n))
        sh(self.p, "git", "init", "-q", "repo")
        self.r = self.p / "repo"
        self.g = ["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "gpg.format=ssh"]
        (self.r / "x").write_text("1")
        sh(self.r, *self.g, "add", "x")
        sh(self.r, *self.g, "commit", "-q", "-m", "x")

    def tearDown(self):
        self.d.cleanup()

    def tag(self, name, key):
        sh(self.r, *self.g, "-c", f"user.signingkey={self.p / key}.pub", "tag", "-s", name, "-m", name)

    def erlaubt(self, key):
        pub = (self.p / f"{key}.pub").read_text().split()
        f = self.p / "signers"
        f.write_text(f"lizenz@zumpelars.de {pub[0]} {pub[1]}\n")
        return f

    def pruefe(self, tag, signers):
        s = f'warn(){{ :; }}\n{FUNKTION}\nsignatur_pruefen "{self.r}" "{tag}" "{signers}"'
        return subprocess.run(["bash", "-c", s], capture_output=True).returncode == 0

    def test_richtige_signatur_wird_akzeptiert(self):
        self.tag("v1", "a")
        self.assertTrue(self.pruefe("v1", self.erlaubt("a")))

    def test_fremde_signatur_wird_abgelehnt(self):
        self.tag("v2", "b")
        self.assertFalse(self.pruefe("v2", self.erlaubt("a")))

    def test_unsignierter_tag_wird_abgelehnt(self):
        sh(self.r, *self.g, "tag", "-a", "v3", "-m", "x")
        self.assertFalse(self.pruefe("v3", self.erlaubt("a")))

    def test_ohne_hinterlegten_schluessel_nur_warnung(self):
        leer = self.p / "leer"
        leer.write_text("# nur Kommentar\n")
        sh(self.r, *self.g, "tag", "-a", "v4", "-m", "x")
        self.assertTrue(self.pruefe("v4", leer))

    def test_skript_nimmt_nur_release_tags(self):
        self.assertIn("releases/latest", SKRIPT)
        self.assertNotIn('reset --hard "origin/main"', SKRIPT)


if __name__ == "__main__":
    unittest.main()
