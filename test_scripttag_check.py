import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest import mock

import scripttag_check as sc

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = open(os.path.join(HERE, "example", "storefront.html")).read()
PASSWORD_PAGE = open(os.path.join(HERE, "example", "password.html")).read()


class StoreTests(unittest.TestCase):
    def test_extracts_urls_and_unescapes(self):
        tags = sc.extract_script_tags(FIXTURE)
        self.assertEqual([t.host for t in tags], ["cdn.reviews-app.example", "widgets.chat-app.example"])
        self.assertEqual(tags[1].url, "https://widgets.chat-app.example/w.js?id=42&shop=demo-store.myshopify.com")
        self.assertEqual(tags[0].shop, "demo-store.myshopify.com")

    def test_no_loader_block(self):
        self.assertIsNone(sc.extract_script_tags("<html><script>var x = 1;</script></html>"))

    def test_empty_list(self):
        html = "function asyncLoad() { if (isLoaded) return; var urls = [];"
        self.assertEqual(sc.extract_script_tags(html), [])

    def run_store(self, html, *extra):
        buf = StringIO()
        with mock.patch.object(sc, "fetch", return_value=html), redirect_stdout(buf):
            code = sc.main(["store", "demo-store.example", *extra])
        return code, buf.getvalue()

    def test_store_report_and_exit_code(self):
        code, out = self.run_store(FIXTURE)
        self.assertEqual(code, 1)
        self.assertIn("2 script tag(s)", out)
        code, out = self.run_store(FIXTURE, "--json")
        self.assertEqual(len(json.loads(out)["script_tags"]), 2)

    def test_shopify_store_without_script_tags(self):
        code, out = self.run_store('<script src="https://cdn.shopify.com/x.js"></script>')
        self.assertEqual(code, 0)
        self.assertIn("no script tags", out)

    def test_not_shopify(self):
        with mock.patch.object(sc, "fetch", return_value="<html>hello</html>"):
            self.assertEqual(sc.main(["store", "example.org"]), 2)

    def test_password_protected_store_is_not_reported_clean(self):
        # example/password.html is a real /password page of a closed development store (store name and token replaced).
        self.assertTrue(sc.looks_like_shopify(PASSWORD_PAGE))
        self.assertIsNone(sc.extract_script_tags(PASSWORD_PAGE))
        out, err = StringIO(), StringIO()
        with mock.patch.object(sc, "fetch", return_value=PASSWORD_PAGE), redirect_stdout(out), redirect_stderr(err):
            code = sc.main(["store", "demo-store.example"])
        self.assertEqual(code, 2)
        self.assertNotIn("no script tags", out.getvalue() + err.getvalue())
        self.assertIn("password-protected", err.getvalue())

    def test_password_protected_store_json(self):
        code, out = self.run_store(PASSWORD_PAGE, "--json")
        self.assertEqual(code, 2)
        data = json.loads(out)
        self.assertEqual(data["error"], "password_protected")
        self.assertTrue(data["message"].startswith("This store is password-protected"), data["message"])

    def test_password_page_detection(self):
        self.assertTrue(sc.is_password_page(PASSWORD_PAGE))
        self.assertTrue(sc.is_password_page(
            '<form method="post" action="/fr-CA/password"><input type="password" name="password"></form>'))
        self.assertFalse(sc.is_password_page(FIXTURE))
        # A login form elsewhere on an open store is not the storefront password page.
        self.assertFalse(sc.is_password_page(
            '<form action="/account/login"><input type="password" name="password"></form>'))


class CodeTests(unittest.TestCase):
    def test_finds_graphql_and_rest(self):
        buf = StringIO()
        with redirect_stdout(buf):
            code = sc.main(["code", os.path.join(HERE, "example", "app"), "--json"])
        hits = json.loads(buf.getvalue())["hits"]
        self.assertEqual(code, 1)
        kinds = sorted(h["kind"].split(" (")[0] for h in hits)
        self.assertEqual(kinds, ["GraphQL scriptTagCreate", "REST ScriptTag resource"])

    def test_one_hit_per_line_most_specific_first(self):
        hits = list(sc.scan_code_text("scriptTagCreate(input: {displayScope: ONLINE_STORE})", "x"))
        self.assertEqual(len(hits), 1)
        self.assertTrue(hits[0].kind.startswith("GraphQL scriptTagCreate"))

    def test_clean_code(self):
        self.assertEqual(list(sc.scan_code_text("const embed = 'app-embed-block';", "x")), [])

    def test_rest_path_variants(self):
        for line in ['"/admin/api/2024-01/script_tags/123.json"', "script_tags/{id}.json", "script_tags/:id.json"]:
            self.assertEqual(len(list(sc.scan_code_text(line, "x"))), 1, line)


if __name__ == "__main__":
    unittest.main()
