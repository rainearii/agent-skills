"""Offline checks for plex.py invite and playlist-add: the request sent, and that nothing is sent without --confirm.
Run: python3 tests/test_plex.py"""
import contextlib, io, os, sys, unittest, xml.etree.ElementTree as ET
from unittest import mock

os.environ["PLEX_TOKEN"] = "x"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import plex

SERVER = ET.fromstring('<MediaContainer><Server><Section id="9001" key="1" title="TV"/>'
                       '<Section id="9002" key="2" title="Movies"/></Server></MediaContainer>')
INVITES = ET.fromstring('<MediaContainer><Invite id="5" email="a@example.com" createdAt="1"/></MediaContainer>')


class Plex(unittest.TestCase):
    def setUp(self):
        self.sent, self.items = [], ["10"]
        for name, fn in (("get", self.get), ("req", self.req),
                         ("tv_xml", lambda p: INVITES if "invites" in p else SERVER)):
            p = mock.patch.object(plex, name, fn); p.start(); self.addCleanup(p.stop)

    def get(self, path, **kw):
        if path == "/identity": return {"MediaContainer": {"machineIdentifier": "MID"}}
        if path == "/playlists":
            return {"MediaContainer": {"Metadata": [{"ratingKey": "7", "title": "P", "leafCount": 99}]}}
        keys = self.items if path.startswith("/playlists/") else [path.rsplit("/", 1)[1]]
        return {"MediaContainer": {"Metadata": [{"ratingKey": k, "title": "T" + k} for k in keys]}}

    def req(self, method, path, **kw):
        self.sent.append((method, path, kw.get("json_body")))
        if method == "PUT": self.items = self.items + self.adds
        return 200

    def run_cli(self, *argv):
        out, code = io.StringIO(), 0
        with mock.patch.object(sys, "argv", ["plex.py", *argv]), contextlib.redirect_stdout(out):
            try: plex.main()
            except SystemExit as e: code = e.code
        return code, out.getvalue()

    def test_invite_preview_sends_nothing(self):
        _, out = self.run_cli("invite", "a@example.com", "--sections", "1")
        self.assertIn("would invite a@example.com to TV, downloads off", out)
        self.assertEqual(self.sent, [])

    def test_invite_converts_section_ids(self):
        self.run_cli("invite", "a@example.com", "--sections", "2,1", "--confirm")
        method, path, body = self.sent[0]
        self.assertEqual((method, path), ("POST", "/api/servers/MID/shared_servers"))
        self.assertEqual(body["shared_server"], {"library_section_ids": [9002, 9001], "invited_email": "a@example.com"})
        self.assertEqual(body["sharing_settings"]["allowSync"], "0")

    def test_invite_unknown_section_is_refused(self):
        code, _ = self.run_cli("invite", "a@example.com", "--sections", "1,8", "--confirm")
        self.assertIn("unknown section", code); self.assertEqual(self.sent, [])

    def test_playlists_counts_items_not_leafcount(self):
        self.assertEqual(self.run_cli("playlists")[1], "7\t1\tP\n")

    def test_playlist_add_preview_sends_nothing(self):
        self.run_cli("playlist-add", "7", "11,12"); self.assertEqual(self.sent, [])

    def test_playlist_add_keeps_order(self):
        self.adds = ["12", "11"]
        code, _ = self.run_cli("playlist-add", "7", "12,11", "--confirm")
        self.assertEqual(code, 0)
        self.assertIn("server%3A%2F%2FMID%2Fcom.plexapp.plugins.library%2Flibrary%2Fmetadata%2F12%2C11", self.sent[0][1])

    def test_playlist_add_wrong_count_fails(self):
        self.adds = ["11"]
        self.assertEqual(self.run_cli("playlist-add", "7", "11,12", "--confirm")[0], 1)


if __name__ == "__main__":
    unittest.main()
