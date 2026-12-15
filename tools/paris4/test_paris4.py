import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import paris4 as p


class Response(io.BytesIO):
    status = 200
    headers = {"ETag": '"v"'}


class Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.enterContext(patch.multiple(p, ROOT=root, DEST=root))
        self.file = root / "meta.json"
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)

    def test_resume(self):
        final = Response(b"bc")
        final.status = 206
        final.headers = dict(Response.headers, **{"Content-Range": "bytes 1-2/3"})
        with patch.object(p, "urlopen", side_effect=[Response(b"a"), final]) as get, \
                patch.object(p.time, "sleep"):
            part, sha = p.transfer(self.file, "meta.json", 3, "v")
            self.assertEqual(get.call_args.args[0].get_header("Range"), "bytes=1-")
            self.assertEqual(part.read_bytes(), b"abc")
            self.assertFalse(self.file.exists())

    def test_audit_and_preserve(self):
        with patch.object(p, "inventory", return_value=[("meta.json", 3, "v")]), \
                patch.object(p, "urlopen", return_value=Response(b"abc")) as get:
            p.run(self.db, "A", False)
            p.run(self.db, "A", True)
            p.run(self.db, "A", False)
            get.assert_called_once()
            self.file.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                p.run(self.db, "A", True)
            with self.assertRaises(RuntimeError):
                p.run(self.db, "A", False)
            self.assertEqual(self.file.read_bytes(), b"bad")

    def test_listing(self):
        for entries in ([], [{"path": "elsewhere/meta.json"}]):
            with patch.object(p, "page", return_value=(entries, None)) as page:
                with self.assertRaises(ValueError):
                    list(p.inventory("A"))
                page.assert_called_once_with(p.TREE.rstrip("/") + "?recursive=false")

    def test_incomplete_store(self):
        with patch.object(p, "page", return_value=([], None)):
            with self.assertRaises(ValueError):
                list(p.inventory("D"))

    def test_version(self):
        with patch.object(p, "urlopen", return_value=Response(b"abc")):
            with self.assertRaises(ValueError):
                p.transfer(self.file, "meta.json", 3, "changed")

    def test_space(self):
        with patch.object(p, "inventory", return_value=[("meta.json", 3, "v")]), \
                patch.object(p.shutil, "disk_usage") as usage:
            usage.return_value.free = 0
            with self.assertRaisesRegex(ValueError, "free space"):
                p.run(self.db, "A", False)

