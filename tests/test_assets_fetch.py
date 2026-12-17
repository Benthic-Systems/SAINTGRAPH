"""Offline tests for fetch redirect allowlist enforcement (no network)."""
import unittest
import urllib.error
import urllib.request

from saintgraph.assets.fetch import (
    ALLOWED_HOSTS, Fetcher, _SafeRedirectHandler, make_safe_opener, url_allowed)


class TestUrlAllowed(unittest.TestCase):
    def test_allowed_hosts_https(self):
        for host in ALLOWED_HOSTS:
            self.assertTrue(url_allowed(f"https://{host}/JP/Faces/f_1.png"))

    def test_rejects_http(self):
        self.assertFalse(url_allowed("http://static.atlasacademy.io/JP/Faces/f_1.png"))

    def test_rejects_other_host(self):
        self.assertFalse(url_allowed("https://evil.example.com/JP/Faces/f_1.png"))

    def test_rejects_non_url(self):
        self.assertFalse(url_allowed("not a url"))


class TestSafeRedirectHandler(unittest.TestCase):
    def setUp(self):
        self.handler = _SafeRedirectHandler(ALLOWED_HOSTS)
        self.req = urllib.request.Request("https://static.atlasacademy.io/JP/Faces/f_1.png")
        self.headers = {}

    def test_allowed_redirect_same_approved_host(self):
        newurl = "https://static.atlasacademy.io/JP/Faces/f_1_real.png"
        new_req = self.handler.redirect_request(self.req, None, 302, "Found", self.headers, newurl)
        self.assertIsNotNone(new_req)
        self.assertEqual(new_req.full_url, newurl)

    def test_allowed_redirect_other_approved_host(self):
        newurl = "https://assets.atlasacademy.io/JP/Faces/f_1_real.png"
        new_req = self.handler.redirect_request(self.req, None, 302, "Found", self.headers, newurl)
        self.assertIsNotNone(new_req)
        self.assertEqual(new_req.full_url, newurl)

    def test_rejected_redirect_unapproved_host(self):
        newurl = "https://evil.example.com/steal.png"
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.handler.redirect_request(self.req, None, 302, "Found", self.headers, newurl)
        self.assertIn("disallowed host", str(ctx.exception))
        self.assertEqual(ctx.exception.url, self.req.full_url)

    def test_rejected_redirect_http_downgrade(self):
        newurl = "http://static.atlasacademy.io/JP/Faces/f_1.png"
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.handler.redirect_request(self.req, None, 302, "Found", self.headers, newurl)
        self.assertIn("disallowed host", str(ctx.exception))

    def test_make_safe_opener_installs_handler(self):
        opener = make_safe_opener()
        handlers = [h for h in opener.handlers if isinstance(h, _SafeRedirectHandler)]
        self.assertEqual(len(handlers), 1)
        self.assertEqual(handlers[0].allowed_hosts, ALLOWED_HOSTS)

    def test_default_transport_still_injectable(self):
        # Existing tests inject transport; Fetcher must accept it.
        calls = []
        fetcher = Fetcher(transport=lambda url: calls.append(url) or b"ok", retries=1)
        res = fetcher.fetch("https://static.atlasacademy.io/x.png")
        self.assertTrue(res.ok)
        self.assertEqual(calls, ["https://static.atlasacademy.io/x.png"])


class TestUrllibGetInitialUrlValidation(unittest.TestCase):
    def test_rejects_http_initial_url(self):
        from saintgraph.assets.fetch import urllib_get
        with self.assertRaises(ValueError) as ctx:
            urllib_get("http://static.atlasacademy.io/JP/Faces/f_1.png")
        self.assertIn("disallowed URL host/scheme", str(ctx.exception))

    def test_rejects_unapproved_host_initial_url(self):
        from saintgraph.assets.fetch import urllib_get
        with self.assertRaises(ValueError) as ctx:
            urllib_get("https://evil.example.com/JP/Faces/f_1.png")
        self.assertIn("disallowed URL host/scheme", str(ctx.exception))

    def test_rejects_non_url_initial(self):
        from saintgraph.assets.fetch import urllib_get
        with self.assertRaises(ValueError):
            urllib_get("not a url")

    def test_fetcher_records_rejected_initial_url(self):
        from saintgraph.assets.fetch import urllib_get
        fetcher = Fetcher(transport=urllib_get, retries=1, backoff_s=0.0, sleep=lambda s: None)
        res = fetcher.fetch("https://evil.example.com/x.png")
        self.assertFalse(res.ok)
        self.assertIn("disallowed URL host/scheme", res.error)


if __name__ == "__main__":
    unittest.main()
