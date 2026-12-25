#!/usr/bin/env python3
"""Check a Shopify store or a Shopify app's code for script tags.

On March 1, 2027 Shopify stops injecting script tags into online store pages.
Anything a store still loads that way stops running on that day.

    python scripttag_check.py store https://your-store.com
    python scripttag_check.py code ./my-shopify-app

Zero dependencies. Python 3.8+.
Source: https://shopify.dev/changelog/online-store-script-tags-deprecation (checked 2026-12-24)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Iterator, List, NamedTuple, Optional, Sequence

SOURCE_URL = "https://shopify.dev/changelog/online-store-script-tags-deprecation"
SHUTDOWN = "2027-03-01"
USER_AGENT = "Mozilla/5.0 (compatible; scripttag-check/1.0; +https://github.com/DmitruNS/shopify-scripttag-check)"

# Shopify's content_for_header loads script tags through asyncLoad():  var urls = ["https:\/\/...", ...];
ASYNC_LOAD = re.compile(r"function\s+asyncLoad\s*\(\)\s*\{.{0,400}?var\s+urls\s*=\s*(\[.*?\])\s*;", re.S)


# ---------- store mode ----------

class ScriptTag(NamedTuple):
    url: str
    host: str
    shop: str


def extract_script_tags(html: str) -> Optional[List[ScriptTag]]:
    """Return script tags found in a storefront page, or None if the page has no asyncLoad block."""
    m = ASYNC_LOAD.search(html)
    if not m:
        return None
    try:
        urls = json.loads(m.group(1))
    except ValueError:
        return None
    out: List[ScriptTag] = []
    for raw in urls:
        if not isinstance(raw, str):
            continue
        url = "https:" + raw if raw.startswith("//") else raw
        parsed = urllib.parse.urlparse(url)
        shop = urllib.parse.parse_qs(parsed.query).get("shop", [""])[0]
        out.append(ScriptTag(url, parsed.netloc, shop))
    return out


def fetch(url: str, timeout: float = 20.0) -> str:
    if "://" not in url:
        url = "https://" + url
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (user-supplied store URL)
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def looks_like_shopify(html: str) -> bool:
    return "cdn.shopify.com" in html or "Shopify.shop" in html or "shopify-digital-wallet" in html


# A closed store answers every page with its /password page (optionally under a locale prefix such as /fr/password).
# That page carries no script tag loader, so without this check a closed store would look clean.
PASSWORD_FORM = re.compile(r"""<form\b[^>]*\baction=["'](?:https?://[^"'/]+)?(?:/[a-z]{2}(?:-[A-Za-z]{2})?)?/password["']""", re.I)
PASSWORD_INPUT = re.compile(r"""<input\b[^>]*\bname=["']password["']""", re.I)
PASSWORD_MESSAGE = ("This store is password-protected, so its pages can't be checked from outside. "
                    "Remove the storefront password while you check, or scan the app's source with the code mode.")


def is_password_page(html: str) -> bool:
    return bool(PASSWORD_FORM.search(html) and PASSWORD_INPUT.search(html))


def run_store(url: str, as_json: bool) -> int:
    try:
        html = fetch(url)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print(f"scripttag_check: could not load {url}: {exc}", file=sys.stderr)
        return 2
    tags = extract_script_tags(html)
    if tags is None:
        if is_password_page(html):
            if as_json:
                print(json.dumps({"store": url, "error": "password_protected", "message": PASSWORD_MESSAGE}, indent=2))
            else:
                print(f"scripttag_check: {url}: {PASSWORD_MESSAGE}", file=sys.stderr)
            return 2
        if not looks_like_shopify(html):
            print(f"scripttag_check: {url} does not look like a Shopify storefront.", file=sys.stderr)
            return 2
        tags = []
    if as_json:
        print(json.dumps({"store": url, "shutdown": SHUTDOWN, "source": SOURCE_URL,
                          "script_tags": [t._asdict() for t in tags]}, indent=2))
    elif not tags:
        print(f"{url}: no script tags found. Nothing on this page depends on them.")
    else:
        print(f"{url}: {len(tags)} script tag(s). Shopify stops loading these on {SHUTDOWN}.\n")
        for i, t in enumerate(tags, 1):
            print(f"  {i:>2}. {t.host}")
            print(f"      {t.url}")
        print("\nEach line is an app (or a leftover from a removed app) that injects code into your store."
              "\nAsk the app's developer whether they have moved to an app embed block or a web pixel."
              f"\nSource: {SOURCE_URL}")
    return 1 if tags else 0


# ---------- code mode ----------

class CodeHit(NamedTuple):
    path: str
    line: int
    kind: str
    text: str


CODE_RULES = [
    (re.compile(r"\bscriptTagCreate\b"), "GraphQL scriptTagCreate (returns a user error since 2026-10-01)"),
    (re.compile(r"\bscriptTagUpdate\b"), "GraphQL scriptTagUpdate (returns a user error since 2026-10-01)"),
    (re.compile(r"script_tags(?:/\d+|/\{[^}]*\}|/:\w+)?\.json"), "REST ScriptTag resource (POST/PUT rejected since 2026-10-01)"),
    (re.compile(r"\bScriptTag\b"), "ScriptTag resource or class"),
    (re.compile(r"\bdisplay_scope\b|\bdisplayScope\b"), "script tag display scope"),
]
SKIP_DIRS = {".git", "node_modules", "vendor", ".venv", "venv", "__pycache__", "dist", "build",
             ".next", "target", ".shopify", "coverage"}
CODE_EXT = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".rb", ".py", ".php", ".go", ".java",
            ".kt", ".cs", ".graphql", ".gql", ".liquid", ".erb", ".json", ".toml", ".yml", ".yaml"}


def scan_code_text(text: str, path: str) -> Iterator[CodeHit]:
    for lineno, line in enumerate(text.splitlines(), 1):
        for pattern, kind in CODE_RULES:
            if pattern.search(line):
                yield CodeHit(path, lineno, kind, line.strip()[:200])
                break  # one hit per line, most specific rule first


def run_code(root: str, as_json: bool) -> int:
    if not os.path.exists(root):
        print(f"scripttag_check: no such path: {root}", file=sys.stderr)
        return 2
    hits: List[CodeHit] = []
    paths = [root] if os.path.isfile(root) else []
    if not paths:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            paths.extend(os.path.join(dirpath, n) for n in sorted(filenames)
                         if os.path.splitext(n)[1].lower() in CODE_EXT)
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        rel = os.path.relpath(path, root) if os.path.isdir(root) else path
        hits.extend(scan_code_text(text, rel))
    if as_json:
        print(json.dumps({"shutdown": SHUTDOWN, "source": SOURCE_URL, "hits": [h._asdict() for h in hits]}, indent=2))
    elif not hits:
        print("No script tag code found.")
    else:
        for h in hits:
            print(f"{h.path}:{h.line}  {h.kind}\n    {h.text}")
        print(f"\n{len(hits)} line(s). Script tags stop loading on {SHUTDOWN}; replace them with an app embed block"
              f"\nin a theme app extension, or a web pixel for analytics. Source: {SOURCE_URL}")
    return 1 if hits else 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Find Shopify script tags before they stop loading on 2027-03-01.")
    sub = p.add_subparsers(dest="mode", required=True)
    s = sub.add_parser("store", help="check a live storefront page")
    s.add_argument("url")
    s.add_argument("--json", action="store_true")
    c = sub.add_parser("code", help="scan a Shopify app's source code")
    c.add_argument("path", nargs="?", default=".")
    c.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.mode == "store":
        return run_store(args.url, args.json)
    return run_code(args.path, args.json)


if __name__ == "__main__":
    sys.exit(main())
