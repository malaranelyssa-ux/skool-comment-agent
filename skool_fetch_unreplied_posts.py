#!/usr/bin/env python3
"""
Skool Fetch Unreplied Posts
Finds recent posts that you haven't commented on yet across your Skool communities.
Outputs JSON for the AI agent to generate comments.
"""

import json
import os
import sys
import time
import shutil
import argparse
from datetime import datetime, timezone, timedelta
from playwright.sync_api import sync_playwright

# ── Configuration via environment variables with sensible defaults ──────────

COOKIE_FILE = os.environ.get(
    "SKOOL_COOKIE_FILE",
    os.path.expanduser("~/.config/skool/cookie.txt")
)

SKOOL_USER_ID = os.environ.get(
    "SKOOL_USER_ID",
    ""  # MUST be set — see README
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
            # Use the first match (most recent, since glob sorts)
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

COMMUNITIES = {
    "rmrs":        {"name": "RMRS",        "slug": "rmrs",        "group_id": "dc483cb4b9ed4236b442301fc284c180"},
    "bos":         {"name": "BOS",         "slug": "bos",         "group_id": "0c60dc308ee84090a5ee3e41ce349cd8"},
    "watch-lover": {"name": "Watch Lover", "slug": "watch-lover", "group_id": "be4f82e80840412a838c81b4967fda9a"},
    "10k-club":    {"name": "10K Club",    "slug": "10k-club",    "group_id": "629ef85bedb248678f83b57179ab4481"},
    "hwp":         {"name": "HWP",         "slug": "hwp",         "group_id": "9cbbc9d7d335406e92626c0be16f07de"},
}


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


def has_user_replied(page, post_id, group_id):
    """Check if the configured user has already commented on this post."""
    if not SKOOL_USER_ID:
        print("WARNING: SKOOL_USER_ID not set — cannot filter out your own replies", file=sys.stderr)
        return False

    result = page.evaluate(f"""
        async () => {{
            const r = await fetch(
                'https://api2.skool.com/posts/{post_id}/comments?group-id={group_id}&limit=5',
                {{ credentials: 'include' }}
            );
            const data = await r.json();
            const children = data?.post_tree?.children || [];
            return children.some(c => c.post.user_id === '{SKOOL_USER_ID}');
        }}
    """)
    return result


def fetch_unreplied_posts(slug, group_id, max_check=10):
    """Fetch posts from a community that the user hasn't replied to."""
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
        page.goto(f"https://www.skool.com/{slug}", wait_until="domcontentloaded", timeout=20000)
        time.sleep(3)

        posts = page.evaluate("""
            () => {
                const trees = window.__NEXT_DATA__?.props?.pageProps?.postTrees;
                if (!trees) return [];
                return trees.map(t => ({
                    id: t.post.id,
                    title: (t.post.metadata?.title || 'Untitled'),
                    content: (t.post.metadata?.content || '').substring(0, 500),
                    comments: t.post.metadata?.comments || 0,
                    upvotes: t.post.metadata?.upvotes || 0,
                    userId: t.post.user_id,
                    username: t.post.user?.name || 'unknown',
                    createdAt: t.post.created_at,
                }));
            }
        """)

        # Filter out own posts, megathreads, and "introduce yourself" threads
        candidates = [
            p for p in posts
            if (SKOOL_USER_ID and p.get("userId") != SKOOL_USER_ID)
            and p["comments"] < 100
            and "introduce yourself" not in (p.get("title") or "").lower()
        ]

        # Sort by recency (newest first) and check top N
        candidates.sort(key=lambda x: x.get("createdAt") or "", reverse=True)
        candidates = candidates[:max_check]

        # Check which ones the user hasn't replied to
        unreplied = []
        for post in candidates:
            if has_user_replied(page, post["id"], group_id):
                continue

            # Fetch full post data for complete content and timestamp
            post_data = page.evaluate(f"""
                async () => {{
                    const r = await fetch('https://api2.skool.com/posts/{post["id"]}', {{credentials:'include'}});
                    return await r.json();
                }}
            """)

            unreplied.append({
                "id": post["id"],
                "title": post["title"],
                "content": post_data.get("metadata", {}).get("content", post["content"]),
                "comments": post["comments"],
                "upvotes": post["upvotes"],
                "username": post["username"],
                "created_at": post_data.get("created_at", post.get("createdAt", "")),
                "image": post_data.get("metadata", {}).get("image_preview", ""),
                "image_small": post_data.get("metadata", {}).get("image_preview_small", ""),
            })

        browser.close()
        return unreplied


def main():
    parser = argparse.ArgumentParser(
        description="Fetch Skool posts needing a comment from you"
    )
    parser.add_argument(
        "--community", required=True, choices=list(COMMUNITIES.keys()),
        help="Community slug (e.g. rmrs, bos, watch-lover)"
    )
    parser.add_argument(
        "--max-check", type=int, default=10,
        help="Max posts to check for unreplied status (default: 10)"
    )
    parser.add_argument(
        "--json", action="store_true", default=True,
        help="Output as JSON (default)"
    )
    args = parser.parse_args()

    if not SKOOL_USER_ID:
        print(json.dumps({
            "error": "SKOOL_USER_ID environment variable is not set. "
                     "Set it to your Skool user ID (32-char hex string).",
            "posts": []
        }))
        sys.exit(1)

    info = COMMUNITIES[args.community]
    if info["group_id"] is None:
        print(json.dumps({"error": f"Group ID not yet known for {args.community}", "posts": []}))
        sys.exit(1)

    posts = fetch_unreplied_posts(info["slug"], info["group_id"], args.max_check)

    output = {
        "community": info["name"],
        "slug": info["slug"],
        "group_id": info["group_id"],
        "today": datetime.now(timezone.utc).strftime("%A, %B %d, %Y"),
        "today_iso": datetime.now(timezone.utc).isoformat(),
        "posts_found": len(posts),
        "posts": posts,
    }

    print(json.dumps(output, indent=2, default=str))


if __name__ == "__main__":
    main()
