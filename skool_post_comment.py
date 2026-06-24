#!/usr/bin/env python3
"""
Skool Post Comment
Posts a comment to a specific Skool post via the API.
Uses Playwright browser to bypass CloudFront WAF.
"""

import json
import os
import sys
import time
import shutil
import argparse
from playwright.sync_api import sync_playwright

# ── Configuration via environment variables with sensible defaults ──────────

COOKIE_FILE = os.environ.get(
    "SKOOL_COOKIE_FILE",
    os.path.expanduser("~/.config/skool/cookie.txt")
)


def _find_chrome():
    """Auto-detect a Chromium executable. Checks env var first, then PATH."""
    env_path = os.environ.get("CHROME_PATH")
    if env_path and os.path.isfile(env_path):
        return env_path

    # Check for playwright-installed browsers in common locations
    candidates = [
        os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome"),
        os.path.expanduser("~/Library/Caches/ms-playwright/chromium-*/chrome-mac/Chromium.app/Contents/MacOS/Chromium"),
        os.path.expanduser("~/AppData/Local/ms-playwright/chromium-*/chrome-win/chrome.exe"),
    ]
    import glob
    for pattern in candidates:
        matches = glob.glob(pattern)
        if matches:
            path = sorted(matches)[-1]
            if os.path.isfile(path):
                return path

    # Fall back to PATH lookup
    for name in ("chromium", "chromium-browser", "google-chrome", "chrome", "google-chrome-stable"):
        found = shutil.which(name)
        if found:
            return found

    raise RuntimeError(
        "Cannot find Chromium. Set CHROME_PATH environment variable or run: "
        "playwright install chromium"
    )


CHROME = _find_chrome()


def load_cookie():
    """Load the auth cookie from the cookie file."""
    if not os.path.exists(COOKIE_FILE):
        sys.exit(f"Cookie file not found: {COOKIE_FILE}\n"
                 f"Set SKOOL_COOKIE_FILE env var or create the file with: "
                 f"echo 'auth_token=YOUR_TOKEN' > {COOKIE_FILE}")

    with open(COOKIE_FILE) as f:
        raw = f.read().strip()

    if not raw or "=" not in raw:
        sys.exit(f"Invalid cookie file format. Expected: name=value")

    return raw.split("=", 1)


def post_comment(group_id, post_id, content):
    """Post a comment to a Skool post. Returns the new comment ID or error."""
    cookie_name, cookie_value = load_cookie()

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME, headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox"]
        )
        context = browser.new_context()
        context.add_cookies([{
            "name": cookie_name, "value": cookie_value,
            "domain": ".skool.com", "path": "/",
            "httpOnly": True, "secure": True, "sameSite": "Lax"
        }])
        page = context.new_page()
        # Navigate to skool.com to establish origin for CORS
        page.goto("https://www.skool.com", wait_until="domcontentloaded", timeout=20000)
        time.sleep(2)

        result = page.evaluate(f"""
            async () => {{
                const r = await fetch('https://api2.skool.com/posts', {{
                    method: 'POST',
                    headers: {{'Content-Type': 'application/json'}},
                    body: JSON.stringify({{
                        metadata: {{ content: {json.dumps(content)} }},
                        group_id: '{group_id}',
                        parent_id: '{post_id}',
                        root_id: '{post_id}',
                        post_type: 'comment'
                    }}),
                    credentials: 'include'
                }});
                const text = await r.text();
                return {{status: r.status, body: text}};
            }}
        """)

        browser.close()

        if result["status"] == 200:
            data = json.loads(result["body"])
            return {"success": True, "comment_id": data.get("id"), "content": content[:80]}
        else:
            return {"success": False, "status": result["status"], "error": result["body"][:200]}


def main():
    parser = argparse.ArgumentParser(description="Post a comment to a Skool post")
    parser.add_argument("--group-id", required=True, help="Skool group ID")
    parser.add_argument("--post-id", required=True, help="Post ID to comment on")
    parser.add_argument("--content", required=True, help="Comment text")
    args = parser.parse_args()

    result = post_comment(args.group_id, args.post_id, args.content)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
