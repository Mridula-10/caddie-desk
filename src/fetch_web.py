"""Step 10B: fetch real policy pages from the courses' own websites, politely.

Rules: robots.txt respected, identifying User-Agent, 2 s between requests,
public pages only (no login / account / checkout / booking engines),
every document stored with its real source_url and a content hash.

Usage:
    python -m src.fetch_web 3     # first 3 courses (a test)
    python -m src.fetch_web       # all remaining courses
"""
import csv
import hashlib
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
import trafilatura
from lxml import html as lxml_html

from src.db import connect

USER_AGENT = "CaddieDeskBot/0.1 (student project; contact: bmridula.10@gmail.com)"
PAUSE = 2.0                # seconds between requests
MAX_PAGES = 5              # per course, including the homepage
MIN_CHARS = 300            # ignore pages with almost no text
KEYWORDS = ("rate", "fee", "price", "polic", "dress", "attire", "faq", "rule",
            "cart", "walk", "pace", "etiquette", "cancel", "reserv", "tee-time", "teetime")
BLOCKED = ("login", "signin", "sign-in", "account", "checkout", "book-now", "booknow",
           "member-portal", "wp-admin", ".pdf", ".jpg", ".png", "mailto:", "tel:",
           "privacy", "cookie", "terms", "accessibility", "careers", "jobs")
LOG = Path("data/web_log.csv")


def host(url):
    return urlparse(url).netloc.lower().removeprefix("www.")


def same_page(a, b):
    return a.rstrip("/").lower() == b.rstrip("/").lower()


def robots_for(client, base):
    """Read the site's robots.txt. Server error -> treat everything as disallowed."""
    rp = RobotFileParser()
    try:
        r = client.get(urljoin(base, "/robots.txt"))
        if r.status_code >= 500:
            rp.parse(["User-agent: *", "Disallow: /"])
        else:
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
    except (httpx.HTTPError, ValueError):
        rp.parse([])
    return rp


def get(client, rp, url):
    """Polite GET. Returns (status, html or None)."""
    if not rp.can_fetch(USER_AGENT, url):
        return "robots", None
    time.sleep(PAUSE)
    try:
        r = client.get(url)
    except (httpx.HTTPError, ValueError) as e:
        return f"error: {type(e).__name__}", None
    if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
        return r.status_code, None
    return r.status_code, r.text


def candidate_links(page_html, base_url):
    """Same-site links that look like rates / policies / rules pages.

    If the course website is a page inside a bigger site (e.g. a city website),
    only follow links in the same section, so we don't wander into water bills.
    """
    try:
        doc = lxml_html.fromstring(page_html)
    except Exception:
        return []
    base_path = urlparse(base_url).path.rstrip("/")
    scope = base_path.rsplit("/", 1)[0] if base_path else ""
    found = []
    for a in doc.xpath("//a[@href]"):
        url = urljoin(base_url, a.get("href")).split("#")[0]
        low, text = url.lower(), (a.text_content() or "").lower()
        if host(url) != host(base_url) or any(b in low for b in BLOCKED):
            continue
        if scope and not urlparse(url).path.startswith(scope):
            continue
        if same_page(url, base_url) or any(same_page(url, f) for f in found):
            continue
        if any(k in low or k in text for k in KEYWORDS):
            found.append(url)
    return found


def extract(page_html, url):
    """Readable text only (menus, footers, cookie banners removed)."""
    try:
        text = trafilatura.extract(page_html, url=url, include_tables=True,
                                   output_format="markdown")
    except Exception:
        text = None
    return text or trafilatura.extract(page_html, url=url, include_tables=True)


def page_title(page_html):
    try:
        t = lxml_html.fromstring(page_html).findtext(".//title")
        return (t or "").strip()[:200] or None
    except Exception:
        return None


def save(cur, course_id, url, title, text, content_hash):
    cur.execute("""
        INSERT INTO document (course_id, doc_type, title, source_url, origin,
                              content_hash, raw_text)
        VALUES (%s, 'web_page', %s, %s, 'web', %s, %s)
        ON CONFLICT (course_id, doc_type, source_url) DO NOTHING
    """, (course_id, title, url, content_hash, text))


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    LOG.parent.mkdir(exist_ok=True)
    new_log = not LOG.exists()
    headers = {"User-Agent": USER_AGENT}
    with connect() as conn, conn.cursor() as cur, \
         httpx.Client(headers=headers, timeout=20, follow_redirects=True) as client, \
         LOG.open("a", newline="", encoding="utf-8") as f:
        log = csv.writer(f)
        if new_log:
            log.writerow(["course", "url", "status", "chars", "note"])

        cur.execute("""SELECT course_id, name, website FROM course
                       WHERE website IS NOT NULL
                         AND course_id NOT IN (SELECT course_id FROM document WHERE origin = 'web')
                       ORDER BY name""")
        courses = cur.fetchall()
        if limit:
            courses = courses[:limit]

        total_saved = 0
        for course_id, name, website in courses:
            base = website.strip()
            if not base.startswith("http"):
                base = "https://" + base
            if not host(base):                     # e.g. website stored as just "https://"
                print(f"\n{name}: bad website value {website!r} - skipped")
                log.writerow([name, website, "", 0, "bad website value"])
                continue

            print(f"\n{name}: {base}")
            rp = robots_for(client, base)
            status, home = get(client, rp, base)
            if home is None:
                print(f"   homepage: {status}")
                log.writerow([name, base, status, 0, "homepage not usable"])
                continue

            urls = [base] + candidate_links(home, base)[:MAX_PAGES - 1]
            seen = set()                           # text hashes saved for this course
            for url in urls:
                st, page = (status, home) if url == base else get(client, rp, url)
                text = extract(page, url) if page else None
                n = len(text or "")
                if n < MIN_CHARS:
                    note = "blocked by robots.txt" if st == "robots" else "too little text"
                else:
                    h = hashlib.sha256(text.encode()).hexdigest()
                    if h in seen:
                        note = "duplicate text"
                    else:
                        seen.add(h)
                        save(cur, course_id, url, page_title(page), text, h)
                        note = "saved"
                        total_saved += 1
                print(f"   {note:22} {n:6} chars  {url}")
                log.writerow([name, url, st, n, note])
            conn.commit()                          # save progress per course

    print(f"\nsaved {total_saved} web pages; details in {LOG}")


if __name__ == "__main__":
    main()