"""Fetch pages that block scripts, with a real, visible Chrome (Playwright, headed).

Used only by the HTML cross-checks (sources/ca/verify_html.py, sources/nl/verify_html.py), never by a
parse. The site's own browser check is left to run (no fingerprint spoofing, no evasion): the profile
under source_documents/.browser-profile keeps whatever clearance the site granted, and if a site still
shows a challenge that needs a human click, the person at the machine clicks it. One page at a time, at
least MIN_GAP seconds apart, nothing fetched twice (callers cache), no crawling.
"""

import time

from common.paths import SOURCE_DIR

PROFILE_DIR = SOURCE_DIR / ".browser-profile"
MIN_GAP = 6.0
CHALLENGE_TITLES = ("just a moment", "security check", "even geduld", "een ogenblik")


class StillBlocked(Exception):
    """The visible browser was still on a challenge page when the wait ran out."""


class HeadedBrowser:
    def __init__(self, profile="default"):
        self._profile = PROFILE_DIR / profile  # one profile per site, so two sites can be fetched side by side
        self._pw = self._ctx = None
        self._last = 0.0

    def __enter__(self):
        from playwright.sync_api import sync_playwright

        self._profile.mkdir(parents=True, exist_ok=True)
        self._pw = sync_playwright().start()
        self._ctx = self._pw.chromium.launch_persistent_context(
            str(self._profile), channel="chrome", headless=False
        )
        return self

    def __exit__(self, *exc):
        self._ctx.close()
        self._pw.stop()

    @staticmethod
    def _settled(page, html, polls=3, limit=120):
        """The page after it has finished loading: a large document streams in, and an early read is cut off.
        Done when the load event has fired and the size has not changed for `polls` reads two seconds apart."""
        try:
            page.wait_for_load_state("load", timeout=limit * 1000)
        except Exception:
            pass
        same, deadline = 0, time.monotonic() + limit
        while same < polls and time.monotonic() < deadline:
            time.sleep(2)
            try:
                now = page.content()
            except Exception:
                same = 0
                continue
            same = same + 1 if len(now) == len(html) else 0
            html = now
        return html

    def get(self, url, ready, wait=600):
        """HTML of `url` once `ready(html)` is true. Waits up to `wait` s for a challenge to clear."""
        pause = self._last + MIN_GAP - time.monotonic()
        if pause > 0:
            time.sleep(pause)
        page = self._ctx.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=90_000)
            deadline = time.monotonic() + wait
            while time.monotonic() < deadline:
                time.sleep(2)
                try:
                    title, html = page.title(), page.content()
                except Exception:  # the page is navigating (a challenge handing over)
                    continue
                if not title.lower().startswith(CHALLENGE_TITLES) and ready(html):
                    return self._settled(page, html)
            raise StillBlocked(f"{url} still showed a challenge or no document after {wait}s")
        finally:
            self._last = time.monotonic()
            page.close()
