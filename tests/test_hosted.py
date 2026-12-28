"""Exercise hosted imports without a network or any real environment credentials."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class HostedStartup(unittest.TestCase):
    def test_readonly_import(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            blocked = Path(folder) / "task"
            blocked.write_text("not a writable directory")
            env = {k: os.environ[k] for k in ("PATH", "PYTHONPATH", "SYSTEMROOT") if k in os.environ}
            env.update(VERCEL="1", SAIKO_HOME=str(blocked / "instance"))
            script = """
from app import app
res = app.test_client().get('/login')
assert res.status_code == 503
assert b'Persistent storage' in res.data
"""
            subprocess.run([sys.executable, "-B", "-c", script], env=env, cwd=root, check=True)
            env["SAIKO_DATABASE_URL"] = "postgresql://unused.invalid/test"
            script = """
from app import app
res = app.test_client().get('/login')
assert res.status_code == 503 and b'SECRET_KEY' in res.data
"""
            subprocess.run([sys.executable, "-B", "-c", script], env=env, cwd=root, check=True)
