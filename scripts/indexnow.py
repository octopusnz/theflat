#!/usr/bin/env python3
"""
Tell IndexNow search engines (Bing, and through it DuckDuckGo and Copilot;
Yandex, Seznam, Naver, Yep) which pages changed in a deploy, so they recrawl
them now instead of whenever they next get round to it.

Changed pages are found by comparing the sitemap that was live before the
deploy with the one just deployed: a URL is submitted when it's new or its
<lastmod> moved. That keeps the daily scheduled redeploys, which usually
change nothing, from re-submitting the whole site every day.

The key is public by design: IndexNow verifies it by fetching
https://theflat.gen.nz/<key>.txt, which must contain the key.

Never fails the deploy: problems are reported as GitHub Actions warnings.

Usage:
  indexnow.py LIVE_SITEMAP NEW_SITEMAP [--all] [--dry-run]
    --all      submit every URL in NEW_SITEMAP (e.g. the first time)
    --dry-run  print what would be submitted without sending it
"""
import json
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

HOST = "theflat.gen.nz"
KEY = "0fbac93a9f7f4fe2a6c52e56f75d29c3"
KEY_LOCATION = f"https://{HOST}/{KEY}.txt"
ENDPOINT = "https://api.indexnow.org/indexnow"
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def warn(message):
    print(f"::warning title=IndexNow::{message}")


def read_sitemap(path):
    """{loc: lastmod} for every <url> in the sitemap at path."""
    root = ET.parse(path).getroot()
    entries = {}
    for url_el in root.findall("s:url", NS):
        loc = (url_el.findtext("s:loc", default="", namespaces=NS) or "").strip()
        lastmod = (url_el.findtext("s:lastmod", default="", namespaces=NS) or "").strip()
        if loc:
            entries[loc] = lastmod
    return entries


def main(argv):
    flags = {a for a in argv if a.startswith("--")}
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2 or flags - {"--all", "--dry-run"}:
        print(__doc__)
        return 2
    live_path, new_path = args

    try:
        new = read_sitemap(new_path)
    except (OSError, ET.ParseError) as e:
        warn(f"couldn't read the new sitemap ({e}); nothing submitted.")
        return 0

    if "--all" in flags:
        urls = list(new)
    else:
        try:
            live = read_sitemap(live_path)
        except (OSError, ET.ParseError) as e:
            # Without the old sitemap every URL would look changed; skip
            # rather than submit the whole site.
            warn(f"couldn't read the live sitemap ({e}); nothing submitted. Run the workflow manually with 'Submit every URL to IndexNow' to resubmit.")
            return 0
        urls = [loc for loc, lastmod in new.items() if live.get(loc) != lastmod]

    urls = [u for u in urls if u.startswith(f"https://{HOST}/")]
    if not urls:
        print("No changed pages to submit.")
        return 0

    print(f"{len(urls)} URL(s) to submit:")
    for u in urls:
        print(f"  {u}")
    if "--dry-run" in flags:
        print("Dry run: nothing sent.")
        return 0

    body = json.dumps({"host": HOST, "key": KEY, "keyLocation": KEY_LOCATION, "urlList": urls[:10000]}).encode()
    request = urllib.request.Request(
        ENDPOINT, data=body, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.status
    except urllib.error.HTTPError as e:
        status = e.code
    except (urllib.error.URLError, TimeoutError) as e:
        warn(f"request failed ({e}); nothing submitted.")
        return 0

    # 200: accepted. 202: accepted, key still being validated (normal for a
    # new key). Anything else means the submission was rejected.
    if status in (200, 202):
        print(f"IndexNow accepted the submission (HTTP {status}).")
    else:
        reasons = {400: "bad request", 403: "key not valid (check the key file is live)", 422: "URLs don't match the host or key", 429: "too many requests"}
        warn(f"submission rejected: HTTP {status} {reasons.get(status, '')}".rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
