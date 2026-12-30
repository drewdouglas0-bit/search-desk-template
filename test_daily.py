import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import app
import daily


class Daily(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        p = Path(folder.name)
        for module, key, value in [
            (daily, "P", p),
            (daily, "CONFIG", p / "daily.json"),
            (daily, "KEYS", p / "keys.json"),
            (app, "DATA", p / "desk.json"),
        ]:
            setting = patch.object(module, key, value)
            setting.start()
            self.addCleanup(setting.stop)
        daily.init()
        self.cfg = json.loads(daily.CONFIG.read_text())
        self.data = {
            "resume": "PRIVATE RESUME",
            "targets": "Design, Research",
            "location": "Boston, Remote",
            "jobs": {},
        }
        app.save(self.data)

    def test_budget(self):
        self.cfg["daily_results"] = 7
        queries = daily.plan(self.data, self.cfg)
        self.assertEqual([q["limit"] for q in queries], [4, 3])
        self.assertNotIn("PRIVATE", json.dumps(queries))
        self.assertEqual(queries[1]["location_types"], ["Remote"])
        self.cfg["daily_results"] = 101
        with self.assertRaises(SystemExit):
            daily.plan(self.data, self.cfg)

    @patch("daily.fetch")
    def test_repeat_and_export(self, fetch):
        fetch.return_value = [
            {
                "application_link": "https://example.org/job",
                "company_name": "Example",
                "job_title": "Research",
                "description": "<p>Testing</p>",
            }
        ]
        for _ in range(2):
            daily.search(daily.plan(self.data, self.cfg), "sample")
        self.assertEqual(fetch.call_count, 2)
        data = app.load()
        self.assertEqual(len(data["jobs"]), 1)
        job = next(iter(data["jobs"].values()))
        job["notes"] = "LOCAL NOTE"
        app.save(data)
        aes = AESGCM(base64.b64decode(json.loads(daily.KEYS.read_text())["KEY"]))
        for share in (False, True):
            daily.CONFIG.write_text(json.dumps(dict(self.cfg, share_resumes=share)))
            daily.build()
            raw = (daily.P / "site/data.bin").read_bytes()
            plain = aes.decrypt(raw[:12], raw[12:], b"data.bin")
            self.assertEqual(b"PRIVATE RESUME" in plain, share)
            self.assertNotIn(b"LOCAL NOTE", plain)
            self.assertIn(b"Testing", plain)
