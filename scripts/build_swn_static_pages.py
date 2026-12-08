#!/usr/bin/env python3
"""
Generate real, crawlable static HTML pages for the campaign-specific SWN
compendium entries (Sectors, Systems, Worlds, NPCs, Ships, Vehicles,
Factions), plus a matching sitemap.xml.

Why: swn/app.js renders the whole compendium as a single-page app at
https://theflat.gen.nz/swn/, with every entry reachable only via a
"#/page/..." hash fragment. Search engines don't index content that's only
reachable through a URL fragment, so none of the ~40 pages of unique
campaign lore (as opposed to the ~500 generic SWN SRD rules-reference
entries, which are intentionally left out of this) were ever indexable —
only the single dashboard URL was. This script reads the same
swn/content/pages.json + swn/content/bodies/*.md that app.js fetches at
runtime and pre-renders one real, path-based HTML page per campaign entry
(e.g. swn/Factions/Some Faction/index.html), so Google can crawl and index
them directly, without executing any JS.

Run after swn/content/ has been synced (scripts/fetch-swn-data.sh) and
before deploying — see .github/workflows/static.yml, which runs this on
every deploy since it only reads files already committed to the repo.

Usage: build_swn_static_pages.py [repo_root]  (defaults to CWD)
"""
import html
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote

import markdown

SITE_ORIGIN = "https://theflat.gen.nz"
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"

# Mirrors swn/app.js — keep these in sync if the app's own constants change.
CAMPAIGN_FOLDERS = ["Sectors", "Systems", "Worlds", "NPCs", "Ships", "Vehicles", "Factions"]
FOLDER_SINGULAR = {
    "Sectors": "Sector", "Systems": "System", "Worlds": "World", "NPCs": "NPC",
    "Ships": "Ship", "Vehicles": "Vehicle", "Factions": "Faction",
}
CATEGORY_ACCENT = {
    "Sectors": "#38bdf8", "Systems": "#38bdf8", "Worlds": "#4ade80",
    "Factions": "#f472b6", "NPCs": "#c084fc", "Ships": "#60a5fa", "Vehicles": "#60a5fa",
}
STAT_FIELDS = [
    ("hit_dice", "HD"), ("ac", "AC"), ("attack_bonus", "Attack"),
    ("saves", "Saves"), ("morale", "Morale"), ("skill_bonus", "Skill Bonus"),
    ("speed", "Speed"),
]

DEFAULT_OG_IMAGE = f"{SITE_ORIGIN}/apple-touch-icon.png"

# Sitemap entries that aren't campaign pages, and the repo files whose last
# commit dates them. Bing and Yandex use <lastmod> to decide what to recrawl
# (and scripts/indexnow.py uses it to decide what to notify them about), so
# it has to move when the page does. Paths missing from git are ignored.
TOP_LEVEL_SOURCES = {
    f"{SITE_ORIGIN}/": ["index.html"],
    f"{SITE_ORIGIN}/rpg.html": ["rpg.html", "rpg.js", "rpg.css"],
    f"{SITE_ORIGIN}/swn/": ["swn/index.html", "swn/app.js", "swn/swn.css", "swn/content/pages.json"],
}

HEAD_ICONS = """\t\t<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
\t\t<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png">
\t\t<link rel="icon" type="image/png" sizes="16x16" href="/favicon-16x16.png">
\t\t<link rel="icon" href="/favicon-96x96.png" type="image/png" sizes="96x96">
\t\t<link rel="manifest" href="/site.webmanifest">
\t\t<link rel="stylesheet" href="/shared.css">
\t\t<link rel="stylesheet" href="/swn/swn.css">"""

CSP = ("default-src 'self'; base-uri 'self'; form-action 'self'; "
       "script-src 'self' 'unsafe-inline' https://www.googletagmanager.com https://www.google-analytics.com https://static.cloudflareinsights.com; "
       "connect-src 'self' https://www.googletagmanager.com https://*.google-analytics.com https://analytics.google.com https://*.analytics.google.com https://*.g.doubleclick.net https://www.google.com https://cloudflareinsights.com https://static.cloudflareinsights.com; "
       "img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; frame-src https://www.googletagmanager.com;")

GTM_HEAD = """\t\t<!-- Google Tag Manager -->
\t\t<script data-cfasync="false">(function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'gtm.start':
\t\tnew Date().getTime(),event:'gtm.js'});var f=d.getElementsByTagName(s)[0],
\t\tj=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
\t\t'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);
\t\t})(window,document,'script','dataLayer','GTM-W8RGXCTR');</script>
\t\t<!-- End Google Tag Manager -->

\t\t<link rel="preconnect" href="https://www.googletagmanager.com">
\t\t<link rel="preconnect" href="https://analytics.google.com">
\t\t<link rel="dns-prefetch" href="https://www.googletagmanager.com">
\t\t<link rel="dns-prefetch" href="https://analytics.google.com">"""

GTM_NOSCRIPT = ('\t\t<noscript><iframe src="https://www.googletagmanager.com/ns.html?id=GTM-W8RGXCTR"\n'
                '\t\theight="0" width="0" title="Google Tag Manager" style="display:none;visibility:hidden"></iframe></noscript>')

THEME_FLASH_SCRIPT = """\t\t<script data-cfasync="false">
\t\t\t// Apply theme BEFORE page render to prevent flash
\t\t\t(function() {
\t\t\t\tconst savedTheme = localStorage.getItem('theme');
\t\t\t\tif (savedTheme === 'light') {
\t\t\t\t\tdocument.documentElement.classList.add('theme-light');
\t\t\t\t}
\t\t\t})();
\t\t</script>"""

THEME_TOGGLE_SCRIPT = """\t\t<script data-cfasync="false">
\t\t\tconst themeToggle = document.getElementById('theme-toggle');
\t\t\tconst themeLabel = document.getElementById('theme-label');
\t\t\tconst htmlEl = document.documentElement;

\t\t\tfunction updateThemeLabel(theme) {
\t\t\t\tthemeLabel.textContent = theme === 'light' ? 'Dark Mode' : 'Light Mode';
\t\t\t}

\t\t\tconst savedTheme = localStorage.getItem('theme');
\t\t\tupdateThemeLabel(savedTheme === 'light' ? 'light' : 'dark');

\t\t\tthemeToggle.addEventListener('click', function () {
\t\t\t\tconst isLight = htmlEl.classList.toggle('theme-light');
\t\t\t\tconst theme = isLight ? 'light' : 'dark';
\t\t\t\ttry { localStorage.setItem('theme', theme); } catch (e) {}
\t\t\t\tupdateThemeLabel(theme);
\t\t\t});
\t\t</script>"""

FOOTER = """\t\t<footer id="site-footer">
\t\t\t<p>
\t\t\t\t<strong>Stars Without Number</strong> was created by Kevin Crawford and published by
\t\t\t\t<a href="https://sine-nomine-publishing.myshopify.com/collections/stars-without-number" target="_blank" rel="noopener">Sine Nomine Publishing<span class="visually-hidden"> (opens in new tab)</span></a>.
\t\t\t</p>
\t\t</footer>"""


def encode_uri_component(segment):
    """Match JS encodeURIComponent's safe set exactly, so a URL built here
    is byte-identical to one swn/app.js builds for the same id."""
    return quote(segment, safe="!*'()")


def id_to_url_path(page_id):
    """The folder segment (Sectors/Systems/.../Factions) is already a plain
    ASCII word and stays as-is; every other segment (the entry's name, which
    is free-text and often contains spaces/apostrophes) is slugified rather
    than percent-encoded. GitHub Pages' directory-index redirect (added when
    a request is missing the trailing slash) reflects the *decoded* path
    into its Location header instead of re-encoding it — so a name like
    "Ashvale's Answer" round-trips through that redirect as a raw, unescaped
    space in the Location header, which is not a valid URI and is exactly
    the "bad URL in the redirect chain" class of error Search Console
    reports. A slug has no characters that ever need encoding, so there's
    nothing for that bug to corrupt."""
    parts = page_id.split("/")
    return "/".join([parts[0]] + [slugify(seg) for seg in parts[1:]])


def page_url(page_id):
    return f"{SITE_ORIGIN}/swn/{id_to_url_path(page_id)}/"


def escape_html(value):
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def escape_md_label(s):
    return str(s).replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", str(text).lower())
    return slug.strip("-")


def human_category(category):
    if not category:
        return "Uncategorized"
    if category.startswith("Compendium/"):
        return category[len("Compendium/"):]
    if category == "Compendium":
        return "Compendium Index"
    if category == "z_templates":
        return "Templates"
    return category


def image_url(image_field, size=None):
    if not image_field:
        return None
    file = str(image_field).strip().split("/")[-1]
    if not file:
        return None
    stem = file.rsplit(".", 1)[0]
    if size == "thumb":
        return "/swn/content/Images/thumb/" + encode_uri_component(stem + ".jpg")
    if size == "webp":
        return "/swn/content/Images/" + encode_uri_component(stem + ".webp")
    return "/swn/content/Images/" + encode_uri_component(file)


# Mirrors RESPONSIVE_WIDTHS in scripts/build_swn_manifest.py (which writes
# the Images/w/<stem>-<W>.webp variants) and swn/app.js — keep in sync.
RESPONSIVE_WIDTHS = (560, 1024)


def webp_srcset(image_field, full_width):
    """srcset for the WebP <source>: each narrower variant that exists (only
    widths below the original are generated) plus the full-size WebP."""
    full = image_url(image_field, "webp")
    if not full or not full_width:
        return full
    stem = str(image_field).strip().split("/")[-1].rsplit(".", 1)[0]
    parts = [
        f"/swn/content/Images/w/{encode_uri_component(f'{stem}-{w}.webp')} {w}w"
        for w in RESPONSIVE_WIDTHS if w < full_width
    ]
    parts.append(f"{full} {full_width}w")
    return ", ".join(parts)


class Compendium:
    def __init__(self, pages, backlinks):
        self.pages = pages
        self.by_id = {p["id"]: p for p in pages}
        self.by_name_lower = {p["name"].lower(): p["id"] for p in pages}
        self.backlinks = backlinks
        self.static_ids = {p["id"] for p in pages if p["folder"] in CAMPAIGN_FOLDERS}

    def resolve(self, wiki_target):
        base = wiki_target.split("#", 1)[0].strip().split("/")[-1]
        return self.by_name_lower.get(base.lower())

    def link_target(self, target_id):
        """Where a resolved wikilink should point: a real static page for
        campaign entries, the SPA hash view (still useful to a human
        reader) for everything else — the ~500 generic SRD entries are
        intentionally not made into static pages (see build script docstring)."""
        if target_id in self.static_ids:
            return page_url_relative(target_id)
        return f"/swn/#/page/{encode_uri_component(target_id)}"

    def get_backlinks(self, page_id):
        raw = self.backlinks.get(page_id, [])
        by_source = {}
        for link in raw:
            src_id = link["id"]
            if src_id not in by_source:
                src_page = self.by_id.get(src_id)
                by_source[src_id] = {
                    "id": src_id,
                    "name": src_page["name"] if src_page else src_id,
                    "fields": [],
                }
            field = link.get("field", "mentions")
            if field not in by_source[src_id]["fields"]:
                by_source[src_id]["fields"].append(field)
        return sorted(by_source.values(), key=lambda e: e["name"].lower())


def page_url_relative(page_id):
    """Absolute path (no origin) — used for internal hrefs so the site
    works identically under any scheme/host."""
    return f"/swn/{id_to_url_path(page_id)}/"


IMAGE_EMBED_RE = re.compile(r"!\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
STATBLOCK_FENCE_RE = re.compile(r"```statblock[\s\S]*?```")


def preprocess_body(body, comp):
    if not body:
        return ""

    body = STATBLOCK_FENCE_RE.sub("", body)

    def replace_image(m):
        target, alt = m.group(1), m.group(2)
        file = target.strip().split("/")[-1]
        src = "/swn/content/Images/" + encode_uri_component(file)
        return f"![{escape_md_label((alt or '').strip())}]({src})"

    body = IMAGE_EMBED_RE.sub(replace_image, body)

    def replace_wikilink(m):
        target, alias = m.group(1), m.group(2)
        clean = target.split("#", 1)[0].strip()
        label = (alias or target).strip()
        target_id = comp.resolve(clean)
        if target_id:
            return f"[{escape_md_label(label)}]({comp.link_target(target_id)})"
        return escape_md_label(label)

    body = WIKILINK_RE.sub(replace_wikilink, body)
    return body


HEADING_RE = re.compile(r"<h2>(.*?)</h2>")


def add_heading_ids(body_html):
    """Assigns each <h2> an id (matching app.js's slugify + collision
    handling) and returns (html_with_ids, toc_entries)."""
    used = {}
    toc = []

    def repl(m):
        # m.group(1) is already-escaped HTML from markdown.markdown() (e.g.
        # "Leadership &amp; Members") — unescape to plain text first so
        # slugify() and the TOC label see a literal "&", matching what the
        # JS app's h.textContent (auto-decoded) would slugify, and so the
        # label doesn't get escaped a second time below.
        text = html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))
        base = slugify(text) or "section"
        hid, n = base, 2
        while hid in used:
            hid = f"{base}-{n}"
            n += 1
        used[hid] = True
        toc.append((hid, text))
        return f'<h2 id="{escape_html(hid)}">{m.group(1)}</h2>'

    return HEADING_RE.sub(repl, body_html), toc


def excerpt_from_html(body_html, limit=155):
    text = re.sub(r"<[^>]+>", " ", body_html)
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    if len(text) <= limit:
        return text
    truncated = text[:limit].rsplit(" ", 1)[0]
    return truncated + "…"


def render_stat_card(fm):
    if fm.get("hit_dice") is None or fm.get("hit_dice") == "":
        return ""
    stats = []
    for key, label in STAT_FIELDS:
        val = fm.get(key)
        if val is None or val == "":
            continue
        stats.append(f'<div class="stat"><div class="value">{escape_html(val)}</div><div class="key">{label}</div></div>')
    if not stats:
        return ""
    return '<div class="stat-card">' + "".join(stats) + "</div>"


def page_link_html(comp, target_id, label=None, cls=None):
    page = comp.by_id.get(target_id)
    label = label if label is not None else (page["name"] if page else target_id)
    title = "" if page else ' title="Not synced to this site"'
    thumb_html = ""
    if page:
        thumb_src = image_url((page.get("frontmatter") or {}).get("image"), "thumb")
        if thumb_src:
            thumb_html = f'<img class="thumb" src="{thumb_src}" alt="" loading="lazy">'
    href = comp.link_target(target_id) if target_id in comp.by_id else "#"
    cls_attr = f' class="{cls}"' if cls else ""
    return f'<a href="{escape_html(href)}"{cls_attr}{title}>{thumb_html}{escape_html(label)}</a>'


def render_page(page, comp, body_html, toc):
    page_id = page["id"]
    fm = page.get("frontmatter") or {}
    raw_type = str(fm["type"]) if fm.get("type") else FOLDER_SINGULAR.get(page["folder"], page["folder"])
    page_type = raw_type[:1].upper() + raw_type[1:]
    accent = CATEGORY_ACCENT.get(page["category"])

    html_parts = []
    html_parts.append('<a class="back-link" href="/swn/#/">← Overview</a>')
    html_parts.append(
        f'<div class="breadcrumb"><a href="/swn/#/browse/{encode_uri_component(page["category"])}">{escape_html(human_category(page["category"]))}</a> / {escape_html(page["name"])}</div>'
    )

    header_style = f' style="border-left-color:{accent}"' if accent else ""
    badge_style = f' style="border-color:{accent};color:{accent}"' if accent else ""
    html_parts.append(f'<div class="page-header"{header_style}><h1>{escape_html(page["name"])}</h1>')
    html_parts.append(f'<span class="badge"{badge_style}>{escape_html(page_type)}</span>')
    if fm.get("status"):
        active_cls = " active" if fm["status"] == "active" else ""
        html_parts.append(f'<span class="badge{active_cls}">{escape_html(fm["status"])}</span>')
    html_parts.append("</div>")

    tags = fm.get("tags") or []
    if tags:
        html_parts.append('<div class="chip-row">' + "".join(f'<span class="chip">{escape_html(t)}</span>' for t in tags) + "</div>")

    page_img_src = image_url(fm.get("image"))
    if page_img_src:
        dims = page.get("image_size")
        has_dims = isinstance(dims, list) and len(dims) == 2
        dim_attrs = f' width="{dims[0]}" height="{dims[1]}"' if has_dims else ""
        srcset = webp_srcset(fm.get("image"), dims[0] if has_dims else None)
        # Near the top and usually the page's largest element: load it
        # eagerly at high priority. Shown at most 280px wide (.page-image).
        html_parts.append(
            '<picture class="page-picture">'
            f'<source srcset="{escape_html(srcset)}" sizes="280px" type="image/webp">'
            f'<img class="page-image" src="{page_img_src}" alt="{escape_html(page["name"])}"{dim_attrs} fetchpriority="high">'
            "</picture>"
        )

    html_parts.append(render_stat_card(fm))

    if len(toc) >= 3:
        toc_links = "".join(f'<a href="#{escape_html(hid)}">{escape_html(text)}</a>' for hid, text in toc)
        html_parts.append(f'<div class="page-toc"><div class="page-toc-title">On this page</div>{toc_links}</div>')

    html_parts.append(f'<div class="page-body">{body_html}</div>')

    if page.get("mtime"):
        html_parts.append(f'<p class="empty-note">Last edited {page["mtime"][:10]}</p>')

    backlinks = comp.get_backlinks(page_id)
    if backlinks:
        shown = backlinks[:24]
        rows = []
        for b in shown:
            why_fields = [f for f in b["fields"] if f != "mentions"]
            why = ", ".join(why_fields) if why_fields else "mentioned in text"
            rows.append(f'<div class="backlink-row">{page_link_html(comp, b["id"])}<span class="why"> — {escape_html(why)}</span></div>')
        more = f'<div class="backlink-more">+{len(backlinks) - len(shown)} more</div>' if len(backlinks) > len(shown) else ""
        html_parts.append(
            f'<div class="backlinks-panel"><div class="backlinks-title">Linked from ({len(backlinks)})</div>' + "".join(rows) + more + "</div>"
        )

    html_parts.append(f'<p class="empty-note"><a href="/swn/#/page/{encode_uri_component(page_id)}">Browse the full interactive compendium →</a></p>')

    return "\n\t\t\t".join(p for p in html_parts if p)


def render_json_ld(page, url, description, og_image):
    """BreadcrumbList (site > compendium > entry) plus an Article for the
    entry. The category level is left out of the breadcrumb on purpose: its
    only URL is a "#/browse/..." SPA fragment, which isn't crawlable."""
    hub_url = f"{SITE_ORIGIN}/swn/"
    article = {
        "@type": "Article",
        "@id": f"{url}#article",
        "headline": page["name"],
        "description": description,
        "url": url,
        "mainEntityOfPage": url,
        # Same @ids as the homepage's graph, but with name/url inlined:
        # Google doesn't reliably resolve an @id defined on another page.
        "isPartOf": {"@type": "WebSite", "@id": f"{SITE_ORIGIN}/#website", "name": "theflat.gen.nz", "url": f"{SITE_ORIGIN}/"},
        "publisher": {"@type": "Organization", "@id": f"{SITE_ORIGIN}/#organization", "name": "theflat.gen.nz", "url": f"{SITE_ORIGIN}/"},
        "articleSection": FOLDER_SINGULAR.get(page["folder"], page["folder"]),
        "inLanguage": "en",
    }
    if og_image:
        article["image"] = og_image
    if page.get("mtime"):
        article["dateModified"] = page["mtime"][:10]
    data = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "theflat.gen.nz", "item": f"{SITE_ORIGIN}/"},
                    {"@type": "ListItem", "position": 2, "name": "SWN Campaign Compendium", "item": hub_url},
                    {"@type": "ListItem", "position": 3, "name": page["name"], "item": url},
                ],
            },
            article,
        ],
    }
    # "</" inside a <script> would end the element early; JSON allows "<\/".
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def render_document(page, comp):
    page_id = page["id"]
    title = f'{page["name"]} - SWN Campaign Compendium'
    fm = page.get("frontmatter") or {}

    body_md = preprocess_body(page.get("body", ""), comp)
    body_html, toc = add_heading_ids(markdown.markdown(body_md, extensions=["tables"]))
    description = excerpt_from_html(body_html) or f'{page["name"]} — Stars Without Number campaign compendium entry.'

    url = page_url(page_id)
    og_image = None
    img = image_url(fm.get("image"))
    if img:
        og_image = SITE_ORIGIN + img

    main_html = render_page(page, comp, body_html, toc)
    json_ld = render_json_ld(page, url, description, og_image)
    twitter_card = "summary_large_image" if og_image else "summary"

    return f"""<!DOCTYPE html>
<html lang="en">
\t<head>
\t\t<meta charset="utf-8">
\t\t<meta name="viewport" content="width=device-width, initial-scale=1">
\t\t<meta http-equiv="Content-Security-Policy" content="{CSP}">

{GTM_HEAD}

{THEME_FLASH_SCRIPT}
\t\t<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)">
\t\t<meta name="theme-color" content="#0b1220" media="(prefers-color-scheme: dark)">
\t\t<meta name="description" content="{escape_html(description)}">
\t\t<link rel="canonical" href="{url}">

\t\t<meta property="og:type" content="article">
\t\t<meta property="og:site_name" content="theflat.gen.nz">
\t\t<meta property="og:locale" content="en_NZ">
\t\t<meta property="og:title" content="{escape_html(title)}">
\t\t<meta property="og:description" content="{escape_html(description)}">
\t\t<meta property="og:url" content="{url}">
\t\t<meta property="og:image" content="{og_image or DEFAULT_OG_IMAGE}">

\t\t<meta name="twitter:card" content="{twitter_card}">
\t\t<meta name="twitter:title" content="{escape_html(title)}">
\t\t<meta name="twitter:image" content="{og_image or DEFAULT_OG_IMAGE}">
\t\t<meta name="twitter:description" content="{escape_html(description)}">

\t\t<script type="application/ld+json">{json_ld}</script>

\t\t<title>{escape_html(title)}</title>
{HEAD_ICONS}
\t</head>
\t<body>
{GTM_NOSCRIPT}

\t\t<a href="#main-content" class="skip-link">Skip to main content</a>

\t\t<div class="site-chrome">
\t\t\t<header>
\t\t\t\t<h1><a href="/swn/">SWN Campaign Compendium</a></h1>
\t\t\t\t<a class="site-link" href="/">← theflat.gen.nz</a>
\t\t\t\t<button type="button" class="theme-toggle" id="theme-toggle">
\t\t\t\t\t<span id="theme-label">Light Mode</span>
\t\t\t\t</button>
\t\t\t</header>
\t\t</div>

\t\t<main id="main-content" tabindex="-1">
\t\t\t{main_html}
\t\t</main>

{FOOTER}

{THEME_TOGGLE_SCRIPT}
\t</body>
</html>
"""


INDEX_LINKS_RE = re.compile(
    r"(<!-- campaign-links:start.*?-->)[\s\S]*?(\n?[ \t]*<!-- campaign-links:end -->)"
)


def build_index_links(repo_root, campaign_pages):
    """Write a plain list of links to every static campaign page into
    swn/index.html, between the campaign-links markers. The hub is otherwise
    an empty "Loading…" shell until app.js runs, so without this its raw HTML
    has no crawlable links to the pages it's the parent of. app.js replaces
    <main>'s contents on load, so visitors never see this list."""
    index_path = repo_root / "swn" / "index.html"
    src = index_path.read_text(encoding="utf-8")
    if not INDEX_LINKS_RE.search(src):
        raise SystemExit("swn/index.html is missing the campaign-links markers")

    indent = "\t\t\t"
    lines = [f'{indent}<nav class="campaign-index" aria-label="Campaign entries">']
    for folder in CAMPAIGN_FOLDERS:
        entries = sorted((p for p in campaign_pages if p["folder"] == folder), key=lambda p: p["name"].lower())
        if not entries:
            continue
        lines.append(f"{indent}\t<h2>{escape_html(folder)}</h2>")
        lines.append(f"{indent}\t<ul>")
        for p in entries:
            lines.append(f'{indent}\t\t<li><a href="{escape_html(page_url_relative(p["id"]))}">{escape_html(p["name"])}</a></li>')
        lines.append(f"{indent}\t</ul>")
    lines.append(f"{indent}</nav>")

    block = "\n".join(lines)
    new_src = INDEX_LINKS_RE.sub(lambda m: f"{m.group(1)}\n{block}{m.group(2)}", src, count=1)
    index_path.write_text(new_src, encoding="utf-8")


def git_lastmod(repo_root, paths):
    """Committer date (W3C datetime) of the newest commit touching any of
    paths, or None when git can't answer reliably: not a repo, git missing,
    or a shallow clone, where every file would date to the one commit
    fetched. The deploy workflow checks out full history for this."""
    try:
        shallow = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--is-shallow-repository"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        if shallow != "false":
            return None
        out = subprocess.run(
            ["git", "-C", str(repo_root), "log", "-1", "--format=%cI", "--", *paths],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        return out or None
    except (OSError, subprocess.CalledProcessError):
        return None


def build_sitemap(repo_root, campaign_pages):
    sitemap_path = repo_root / "sitemap.xml"
    ET.register_namespace("", SITEMAP_NS)
    tree = ET.parse(sitemap_path)
    root = tree.getroot()
    ns = {"s": SITEMAP_NS}

    prefix = f"{SITE_ORIGIN}/swn/"
    # Keep every existing entry except stale campaign-page entries from a
    # previous run of this script (identified by a /swn/<Folder>/... path
    # with more than the two segments the app's own single dashboard URL
    # "https://theflat.gen.nz/swn/" has).
    for url_el in list(root.findall("s:url", ns)):
        loc_el = url_el.find("s:loc", ns)
        loc = loc_el.text if loc_el is not None else ""
        if loc.startswith(prefix) and loc != prefix:
            root.remove(url_el)
            continue
        if loc in TOP_LEVEL_SOURCES:
            lastmod = git_lastmod(repo_root, TOP_LEVEL_SOURCES[loc])
            if lastmod:
                lastmod_el = url_el.find("s:lastmod", ns)
                if lastmod_el is None:
                    lastmod_el = ET.SubElement(url_el, f"{{{SITEMAP_NS}}}lastmod")
                lastmod_el.text = lastmod
            else:
                print(f"warning: no git date for {loc}; kept its existing <lastmod>", file=sys.stderr)

    for page in campaign_pages:
        url_el = ET.SubElement(root, f"{{{SITEMAP_NS}}}url")
        ET.SubElement(url_el, f"{{{SITEMAP_NS}}}loc").text = page_url(page["id"])
        lastmod_el = ET.SubElement(url_el, f"{{{SITEMAP_NS}}}lastmod")
        lastmod_el.text = (page.get("mtime") or "")[:10]

    ET.indent(tree, space="  ")
    tree.write(sitemap_path, encoding="UTF-8", xml_declaration=True)
    with open(sitemap_path, "a", encoding="utf-8") as f:
        f.write("\n")


INDEX_JSON_LD_RE = re.compile(
    r"(<!-- swn-jsonld:start.*?-->)[\s\S]*?(\n?[ \t]*<!-- swn-jsonld:end -->)"
)
LLMS_LINKS_RE = re.compile(
    r"(<!-- swn-pages:start.*?-->)[\s\S]*?(\n?<!-- swn-pages:end -->)"
)


def sorted_by_folder(campaign_pages):
    for folder in CAMPAIGN_FOLDERS:
        entries = sorted((p for p in campaign_pages if p["folder"] == folder), key=lambda p: p["name"].lower())
        if entries:
            yield folder, entries


def build_index_json_ld(repo_root, campaign_pages):
    """Structured data for the compendium hub, between the swn-jsonld markers
    in swn/index.html's <head>: a CollectionPage whose ItemList is every
    static campaign page, so search engines can read the hub's children
    without running app.js."""
    index_path = repo_root / "swn" / "index.html"
    src = index_path.read_text(encoding="utf-8")
    if not INDEX_JSON_LD_RE.search(src):
        raise SystemExit("swn/index.html is missing the swn-jsonld markers")

    hub_url = f"{SITE_ORIGIN}/swn/"
    items = []
    for _, entries in sorted_by_folder(campaign_pages):
        for p in entries:
            items.append({"@type": "ListItem", "position": len(items) + 1, "name": p["name"], "url": page_url(p["id"])})
    data = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "@id": f"{hub_url}#page",
                "name": "SWN Campaign Compendium",
                "description": "Stars Without Number campaign compendium — factions, worlds, NPCs, ships and rules reference for the Kestrel System campaign.",
                "url": hub_url,
                "inLanguage": "en",
                "isPartOf": {"@type": "WebSite", "@id": f"{SITE_ORIGIN}/#website", "name": "theflat.gen.nz", "url": f"{SITE_ORIGIN}/"},
                "publisher": {"@type": "Organization", "@id": f"{SITE_ORIGIN}/#organization", "name": "theflat.gen.nz", "url": f"{SITE_ORIGIN}/"},
                "mainEntity": {"@type": "ItemList", "numberOfItems": len(items), "itemListElement": items},
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "theflat.gen.nz", "item": f"{SITE_ORIGIN}/"},
                    {"@type": "ListItem", "position": 2, "name": "SWN Campaign Compendium", "item": hub_url},
                ],
            },
        ],
    }
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    indent = "\t\t"
    block = f'{indent}<script type="application/ld+json">{payload}</script>'
    new_src = INDEX_JSON_LD_RE.sub(lambda m: f"{m.group(1)}\n{block}{m.group(2)}", src, count=1)
    index_path.write_text(new_src, encoding="utf-8")


def build_llms_links(repo_root, campaign_pages):
    """List every static campaign page in llms.txt, between the swn-pages
    markers, so LLM tools that read it get direct links to the lore."""
    llms_path = repo_root / "llms.txt"
    src = llms_path.read_text(encoding="utf-8")
    if not LLMS_LINKS_RE.search(src):
        raise SystemExit("llms.txt is missing the swn-pages markers")

    lines = []
    for folder, entries in sorted_by_folder(campaign_pages):
        lines.append(f"\n### {folder}\n")
        for p in entries:
            lines.append(f"- [{escape_md_label(p['name'])}]({page_url(p['id'])})")
    block = "\n".join(lines)
    new_src = LLMS_LINKS_RE.sub(lambda m: f"{m.group(1)}\n{block}\n{m.group(2)}", src, count=1)
    llms_path.write_text(new_src, encoding="utf-8")


def main():
    repo_root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path.cwd()
    content_dir = repo_root / "swn" / "content"
    pages_data = json.loads((content_dir / "pages.json").read_text(encoding="utf-8"))
    all_pages = pages_data["pages"]
    backlinks = pages_data.get("backlinks", {})

    bodies_dir = content_dir / "bodies"
    for page in all_pages:
        body_path = bodies_dir / f"{page['id']}.md"
        page["body"] = body_path.read_text(encoding="utf-8") if body_path.exists() else ""

    comp = Compendium(all_pages, backlinks)
    campaign_pages = [p for p in all_pages if p["folder"] in CAMPAIGN_FOLDERS]

    written = 0
    for page in campaign_pages:
        out_dir = repo_root / "swn" / id_to_url_path(page["id"])
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "index.html").write_text(render_document(page, comp), encoding="utf-8")
        written += 1

    build_sitemap(repo_root, campaign_pages)
    build_index_links(repo_root, campaign_pages)
    build_index_json_ld(repo_root, campaign_pages)
    build_llms_links(repo_root, campaign_pages)

    print(f"Wrote {written} static campaign pages and updated sitemap.xml, swn/index.html and llms.txt")


if __name__ == "__main__":
    main()
