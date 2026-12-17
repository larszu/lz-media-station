"""Offline installation/update and live station licensing smoke tests.

Only fixture Git repositories, throwaway SSH keys and loopback HTTP are used.
The installer OS commands are stubs; do not treat this as a Raspberry Pi test.
"""
import contextlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import lizenz_hilfe as H

ROOT = Path(__file__).resolve().parent.parent


def execute(*args, **kwargs):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=30, **kwargs).stdout.strip()


@unittest.skipUnless(all(shutil.which(x) for x in ("git", "ssh-keygen", "bash")), "Git/SSH/Bash required")
class UpdateInstallerSmoke(unittest.TestCase):
    def test_signed_update_preserves_installation_and_untrusted_updates_do_not_replace_it(self):
        with tempfile.TemporaryDirectory() as scratch:
            tmp = Path(scratch)
            home, fake_bin, fixture = (tmp / name for name in ("home", "bin", "fixture"))
            for folder in (home, fake_bin, fixture):
                folder.mkdir()
            for binary in ("sudo", "systemctl"):
                stub = fake_bin / binary
                stub.write_text("#!/bin/sh\nexit 0\n")
                stub.chmod(0o700)

            env = dict(os.environ, HOME=str(home), PATH=str(fake_bin) + os.pathsep + os.environ["PATH"],
                       GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file")
            env.pop("BRANCH", None)
            def git(repo, *args):
                return execute("git", "-C", str(repo), *args, env=env)

            keys = [tmp / key for key in ("approved", "other")]
            for key in keys:
                execute("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key), env=env)
            approved_pub = keys[0].with_suffix(".pub").read_text().split()[:2]
            git(fixture, "init", "-q")
            git(fixture, "config", "user.name", "Media Station smoke fixture")
            git(fixture, "config", "user.email", "fixture@example.invalid")
            git(fixture, "config", "gpg.format", "ssh")
            allowlist = fixture / "update-signers"
            allowlist.write_text("fixture@example.invalid " + " ".join(approved_pub) + "\n")

            marker = fixture / "VERSION"
            for version, key in (("v1.0.0", keys[0]), ("v1.0.1", keys[1]),
                                 ("v1.0.2", None), ("v1.0.3", keys[0])):
                marker.write_text(version + "\n")
                git(fixture, "add", "VERSION", "update-signers")
                git(fixture, "commit", "-qm", version)
                if key:
                    git(fixture, "-c", f"user.signingkey={key}.pub", "tag", "-s", version, "-m", version)
                else:
                    git(fixture, "tag", "-a", version, "-m", version)

            installer = tmp / "install.sh"
            source, count = re.subn(r'^REPO_URL="[^"]+"$', f'REPO_URL="{fixture}"',
                                    (ROOT / "install_pi.sh").read_text(), count=1, flags=re.M)
            self.assertEqual(count, 1)
            installer.write_text(source)
            app = home / "lz-media-station"

            def install(tag):
                return subprocess.run(["bash", str(installer)], cwd=tmp,
                                      env=dict(env, LZ_VERSION=tag), check=False,
                                      capture_output=True, text=True, timeout=30)

            initial = install("v1.0.0")
            self.assertEqual(initial.returncode, 0, initial.stdout + initial.stderr)
            old_head = git(app, "rev-parse", "HEAD")
            config = app / "config.json"
            media = app / "videos" / "fixture.mp4"
            config.write_text('{"system_name":"fixture"}\n')
            media.write_bytes(b"fixture media")
            data = (config.read_bytes(), media.read_bytes())
            for tag in ("v1.0.1", "v1.0.2"):
                denied = install(tag)
                self.assertNotEqual(denied.returncode, 0)
                self.assertIn("ist ungueltig", denied.stdout)
                self.assertEqual(git(app, "rev-parse", "HEAD"), old_head)
                self.assertEqual((config.read_bytes(), media.read_bytes()), data)

            signed = install("v1.0.3")
            self.assertEqual(signed.returncode, 0, signed.stdout + signed.stderr)
            self.assertEqual(git(app, "rev-parse", "HEAD"), git(fixture, "rev-parse", "v1.0.3^{commit}"))
            self.assertEqual((config.read_bytes(), media.read_bytes()), data)


class StationLicenseSmoke(unittest.TestCase):
    def test_existing_installation_and_perpetual_license_survive_restarts(self):
        with tempfile.TemporaryDirectory() as scratch:
            tmp = Path(scratch)
            app = tmp / "station"
            shutil.copytree(ROOT, app, ignore=shutil.ignore_patterns(
                ".git", "__pycache__", "node_modules", "dist", "wiedergabe.sqlite",
                "config.json", ".station_id", "videos", "audio", "images", "subtitles"))
            shutil.copy(app / "tests" / "fixtures" / "config-3x-pro.json", app / "config.json")
            home = tmp / "home"
            home.mkdir()
            licenses = tmp / "licenses"
            env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                       LZ_LIZENZ_ORDNER=str(licenses), LZ_LIZENZPFLICHT="1",
                       PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1")

            # The public test key is injected only in the throwaway process.
            # Start main() itself, including its real disk-backed Controller and HTTP server.
            launch = ("import sys; sys.path.insert(0, 'tests'); "
                      "import lizenz, lizenz_hilfe, main; "
                      "lizenz.OEFFENTLICHE_SCHLUESSEL = lizenz_hilfe.TEST_SCHLUESSEL; main.main()")
            http = urllib.request.build_opener(urllib.request.ProxyHandler({}))

            @contextlib.contextmanager
            def station():
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    port = sock.getsockname()[1]
                with tempfile.TemporaryFile(mode="w+t") as log:
                    p = subprocess.Popen([sys.executable, "-c", launch, "--host", "127.0.0.1",
                                          "--port", str(port)], cwd=app, env=env, stdout=log, stderr=log)
                    def request(path, data=None, method=None):
                        body = None if data is None else json.dumps(data).encode()
                        req = urllib.request.Request(f"http://127.0.0.1:{port}" + path, data=body,
                                                     method=method, headers={"Content-Type": "application/json"})
                        try:
                            with http.open(req, timeout=2) as res:
                                return res.status, res.read()
                        except urllib.error.HTTPError as error:
                            return error.code, error.read()

                    try:
                        until = time.monotonic() + 8
                        while time.monotonic() < until and p.poll() is None:
                            try:
                                if request("/api/identity")[0] == 200:
                                    break
                            except (urllib.error.URLError, OSError):
                                time.sleep(0.1)
                        else:
                            log.seek(0)
                            self.fail(log.read())
                        yield request
                    finally:
                        if p.poll() is None:
                            p.terminate()
                        try:
                            p.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            p.kill()
                            p.wait(timeout=5)

            def state(request):
                code, raw = request("/api/lizenz")
                self.assertEqual(code, 200)
                return json.loads(raw)

            (app / "RELEASE_DATUM").write_text("2025-01-03\n")
            with station() as request:
                current = state(request)
                self.assertEqual(current["edition"], "free")
                self.assertTrue(current["lizenzpflicht"])
                self.assertIn("layouts", current["bestand_weiter"])
                self.assertEqual(request("/display")[0], 200)
                self.assertEqual(request("/api/layouts", {"name": "New Fixture"})[0], 402)
                # The cutoff is in the past at the current clock date, but after this release.
                perpetual = H.testlizenz(updates_bis="2025-01-03", ausgestellt="2024-01-03")
                self.assertEqual(request("/api/lizenz", {"text": perpetual})[0], 200)
                self.assertEqual(state(request)["edition"], "pro")
                self.assertEqual(request("/api/lizenz", {"text": "invalid"})[0], 422)
                self.assertEqual(state(request)["edition"], "pro")
                self.assertTrue(any(licenses.glob("*.lzlizenz")))

            with station() as request:
                self.assertEqual(state(request)["edition"], "pro")
                self.assertEqual(request("/display")[0], 200)
            (app / "RELEASE_DATUM").write_text("2025-01-04\n")
            with station() as request:
                self.assertEqual(state(request)["edition"], "free")
                self.assertIn("layouts", state(request)["bestand_weiter"])
                self.assertEqual(request("/display")[0], 200)
            (app / "RELEASE_DATUM").write_text("2025-01-03\n")
            with station() as request:
                self.assertEqual(state(request)["edition"], "pro")


if __name__ == "__main__":
    unittest.main()
