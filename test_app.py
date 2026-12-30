import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app


class Desk(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = patch.object(app, "DATA", Path(tmp.name) / "private/desk.json")
        data.start()
        self.addCleanup(data.stop)
        self.client = app.app.test_client()

    def post(self, path, **fields):
        return self.client.post(
            path, data=dict(token=app.TOKEN, **fields), follow_redirects=True
        )

    def test_workflow(self):
        self.assertIn(b"Add a job", self.client.get("/").data)
        self.post(
            "/profile",
            resume="Example\n- Writing\n- Design\nPrior job\n- Research",
            targets="Designer",
            location="Remote",
        )
        role = {
            "company": "Example",
            "title": "Designer",
            "location": "Remote",
            "url": "",
            "description": "Design",
            "notes": "<script>",
            "stage": "Applied",
        }
        page = self.post("/job", **role)
        self.assertIn(b"&lt;script&gt;", page.data)
        key = next(iter(app.load()["jobs"]))
        draft = self.client.get("/resume/" + key)
        self.assertIn(b"- Design\n- Writing\nPrior job\n- Research", draft.data)
        role["stage"] = "Interview"
        self.post("/job", key=key, **role)
        self.assertEqual(app.load()["jobs"][key]["stage"], "Interview")
        role["url"] = "javascript:alert(1)"
        self.assertEqual(self.post("/job", **role).status_code, 400)
        self.assertEqual(self.client.post("/job").status_code, 403)

    def test_review(self):
        doc = app.Document()
        doc.add_paragraph("Example resume")
        buf = io.BytesIO()
        doc.save(buf)
        for name, content in [
            ("test.txt", b"Example resume"),
            ("test.docx", buf.getvalue()),
        ]:
            page = self.post(
                "/profile", file=(io.BytesIO(content), name), targets="", location=""
            )
            self.assertIn(b"Example resume", page.data)
            self.assertFalse(app.DATA.exists())

    @patch("app.urlopen")
    def test_search(self, fetch):
        self.post("/profile", resume="Example", targets="Designer", location="Remote")
        for _ in range(2):
            fetch.return_value = io.BytesIO(
                b'{"jobs":[{"title":"Designer","location":{"name":"Remote"},"absolute_url":"https://example.org/job"},{"title":"Writer","absolute_url":"https://example.org/other"}]}'
            )
            self.assertEqual(self.post("/discover", board="example").status_code, 200)
        self.assertEqual(len(app.load()["jobs"]), 1)
