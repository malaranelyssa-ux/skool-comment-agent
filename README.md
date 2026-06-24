# Skool Comment Agent

> Auto-generate and post personalized, warm comments on Skool posts across your communities. Powered by AI (LLM) + Playwright browser automation.

## Overview

This agent automatically finds un-engaged posts across your Skool communities and generates comments in your voice — warm, direct, coach-like, and short. It's a two-stage pipeline:

1. **Fetch:** `skool_fetch_unreplied_posts.py` extracts posts from `__NEXT_DATA__`, filters out your own posts, megathreads, and already-replied-to posts
2. **Generate + Post:** Your AI agent reads the JSON, picks 2-3 posts, generates personalized comments, and posts them via `skool_post_comment.py`

**Key capabilities:**
- Works across RMRS, BOS, Watch Lover, 10K Club, and HWP communities (easily extensible)
- Fetches FULL post content from API (not truncated like `__NEXT_DATA__`)
- Skips your own posts, megathreads (>100 comments), and posts you already replied to
- Bypasses CloudFront WAF via Playwright browser `fetch()`
- Portable — runs anywhere with Python + Playwright. No hardcoded paths.

## How It Works

```
┌─────────────────────────────────────────────────────┐
│              Cron job runs daily                     │
│                                                      │
│  1. skool_fetch_unreplied_posts.py                   │
│     ├─ Launch Playwright → headless Chrome           │
│     ├─ Load community page → extract __NEXT_DATA__   │
│     ├─ Filter: not your posts, not megathreads       │
│     ├─ Check each candidate: did you already reply?  │
│     ├─ Fetch FULL post content from GET /posts/{id}  │
│     └─ Output JSON with today's date + posts         │
│                                                      │
│  2. AI Agent (LLM)                                   │
│     ├─ Reads JSON                                    │
│     ├─ Picks 2-3 posts (prioritize 0-5 comments)     │
│     ├─ Generates specific, personalized comments     │
│     └─ Posts via skool_post_comment.py               │
│                                                      │
│  3. skool_post_comment.py                            │
│     ├─ Launch Playwright → headless Chrome           │
│     └─ POST /posts with comment payload              │
└─────────────────────────────────────────────────────┘
```

## Supported Communities

| Community | Slug | Group ID |
|-----------|------|----------|
| RMRS | rmrs | dc483cb4b9ed4236b442301fc284c180 |
| BOS | bos | 0c60dc308ee84090a5ee3e41ce349cd8 |
| Watch Lover | watch-lover | be4f82e80840412a838c81b4967fda9a |
| 10K Club | 10k-club | 629ef85bedb248678f83b57179ab4481 |
| HWP | hwp | 9cbbc9d7d335406e92626c0be16f07de |

To add a new community: add it to the `COMMUNITIES` dict in `skool_fetch_unreplied_posts.py`.

## Prerequisites

- **Python 3.9+**
- **Playwright** with Chromium: `pip install playwright && playwright install chromium`
- **Skool auth cookie** — a valid `auth_token` cookie from a Skool login session
- **Your Skool user ID** — a 32-character hex string identifying your account
- **An AI agent or LLM** to generate the comments (Claude, GPT, Hermes Agent, etc.)

### Getting a Skool Auth Cookie

1. Log into Skool in Chrome
2. Open DevTools → Application → Cookies → `.skool.com`
3. Copy the `auth_token` value
4. Create the cookie file: `echo "auth_token=YOUR_TOKEN_VALUE" > ~/.config/skool/cookie.txt`
5. `chmod 600 ~/.config/skool/cookie.txt`

### Finding Your Skool User ID

1. Open DevTools → Network tab while browsing Skool
2. Look for a request to `api2.skool.com/self`
3. The response includes `"id": "YOUR_USER_ID"` — copy the 32-character hex string
4. Or: right-click any of your own posts, inspect element, and look for `user_id` in `__NEXT_DATA__`

## Setup

```bash
# Clone
git clone https://github.com/YOUR_USERNAME/skool-comment-agent.git
cd skool-comment-agent

# Install dependencies
pip install playwright
playwright install chromium

# Configure
cp .env.example .env
# Edit .env with your values (see .env.example for details)

# Create cookie directory and file
mkdir -p ~/.config/skool
echo "auth_token=YOUR_TOKEN" > ~/.config/skool/cookie.txt
chmod 600 ~/.config/skool/cookie.txt

# Set your user ID
export SKOOL_USER_ID="your-32-char-hex-id"
```

Or, if you prefer not to use a `.env` file, set everything via environment variables:

```bash
export SKOOL_COOKIE_FILE="/path/to/your/cookie.txt"
export SKOOL_USER_ID="your-32-char-hex-id"
# CHROME_PATH is optional — auto-detected if not set
```

## Usage

### Step 1: Fetch unreplied posts

```bash
# Fetch posts needing comments for a community
python skool_fetch_unreplied_posts.py --community rmrs --max-check 10

# Output: JSON with today's date, community info, and posts array
```

Sample output:

```json
{
  "community": "RMRS",
  "slug": "rmrs",
  "group_id": "dc483cb4b9ed4236b442301fc284c180",
  "today": "Tuesday, June 24, 2026",
  "today_iso": "2026-06-24T12:00:00.000000+00:00",
  "posts_found": 7,
  "posts": [
    {
      "id": "abc123...",
      "title": "What do you think of this navy suit?",
      "content": "Full post text here — the script fetches complete content...",
      "comments": 3,
      "upvotes": 12,
      "username": "John D.",
      "created_at": "2026-06-24T10:30:00.000Z"
    }
  ]
}
```

### Step 2: Generate and post comments

Feed the JSON to your AI agent. Use the prompt template in `references/antonio-voice-guide.md`. Then post each generated comment:

```bash
# Post a comment to a specific post
python skool_post_comment.py \
  --group-id dc483cb4b9ed4236b442301fc284c180 \
  --post-id abc123... \
  --content "That navy suit is sharp — the double-breasted cut works well on your frame. What shoes are you pairing with it?"
```

### Manual Full Sweep

To comment on ALL unreplied posts on page 1 (not just 2-3):

```bash
# Fetch all candidates
python skool_fetch_unreplied_posts.py --community rmrs --max-check 99 > rmrs_posts.json

# Read each post and batch-post comments
# Loop through posts in rmrs_posts.json and call skool_post_comment.py for each
```

Example batch loop:

```bash
python skool_fetch_unreplied_posts.py --community rmrs --max-check 99 | \
  python -c "
import json, sys, subprocess
data = json.load(sys.stdin)
for post in data['posts']:
    # Feed each post to your AI agent for comment generation
    # Then call skool_post_comment.py
    print(f\"Post: {post['title']} by {post['username']}\")
    print(f\"Content: {post['content'][:200]}...\")
    print('---')
"
```

## Comment Voice Guidelines

The AI agent generating comments should follow these principles (full guide: `references/antonio-voice-guide.md`):

- **Tone:** Close friend who's also your coach. Warm, direct, a little playful when it fits.
- **Length:** Very short — 1-3 sentences max.
- **Style:** Contractions (you're, that's). Natural and conversational.
- **Emojis:** Allowed but use sparingly — for warmth or emphasis, not decoration.
- **Questions:** If the post asks for advice, ask one sharp follow-up question.
- **Specificity is MANDATORY:** Reference something specific from the person's post — a brand they mentioned, a piece they wore, a question they asked. NEVER write a comment that could apply to any post.
- **Date awareness:** Note `created_at` vs `today`. Acknowledge older posts ("Catching up on this...").

### Examples

**BAD (generic):** "Looking sharp! Keep it up."
**GOOD (specific):** "That Brooks Brothers linen jacket is a solid summer piece. How's it handle in the heat?"

**BAD (generic):** "Great advice, thanks for sharing."
**GOOD (specific):** "The navy and linen combo works. What pocket square did you go with?"

**BAD (generic):** "Nice watch!"
**GOOD (specific):** "The Seiko 5 Sports punches way above its weight. How's the lume on that one?"

## Post Selection Priorities

When picking which posts to comment on, prioritize:

1. Posts with **0-5 comments** (need the most love)
2. **Recent posts** (last 48 hours)
3. Posts **asking questions or seeking advice**

## Cron Job Scheduling

One run per community per day, staggered 2 hours apart. Example schedule (adjust timezone to yours):

| Time | Community | Cron (UTC) |
|------|-----------|------------|
| 11 AM PHT | RMRS | `0 3 * * *` |
| 1 PM PHT | BOS | `0 5 * * *` |
| 3 PM PHT | Watch Lover | `0 7 * * *` |
| 5 PM PHT | 10K Club | `0 9 * * *` |
| 7 PM PHT | HWP | `0 11 * * *` |

Each run posts 2-3 comments. Total: ~10-15 comments/day.

```bash
# Example cron entry (RMRS at 11 AM PHT = 3 AM UTC)
0 3 * * * cd /path/to/skool-comment-agent && python skool_fetch_unreplied_posts.py --community rmrs --max-check 10 > /tmp/rmrs_posts.json && [your AI agent processes /tmp/rmrs_posts.json and calls skool_post_comment.py]
```

**Tips for cron setup:**
- Source your environment variables or use a wrapper script: `env SKOOL_USER_ID=... SKOOL_COOKIE_FILE=... python ...`
- Redirect stderr to a log file for debugging: `2>> /tmp/skool-comment-agent.log`

## API Endpoint

```
POST https://api2.skool.com/posts
Body: {
  "metadata": {"content": "Comment text here"},
  "group_id": "<group_id>",
  "parent_id": "<post_id>",
  "root_id": "<post_id>",
  "post_type": "comment"
}
```

- Content MUST be under `metadata.content` (top-level `content` returns 422)
- Minimum ~20 characters
- Must use browser `fetch()` with `credentials: 'include'` (CloudFront WAF blocks server-side POST/PUT)

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `SKOOL_USER_ID` | **Yes** | — | Your Skool user ID (32-char hex) |
| `SKOOL_COOKIE_FILE` | No | `~/.config/skool/cookie.txt` | Path to auth cookie file |
| `CHROME_PATH` | No | Auto-detected | Path to Chromium executable |

## Limitations

- **Page 1 only:** Only page 1 posts (33 max) are checked
- **Per-comment browser launch:** Each comment requires a separate Playwright launch (~3-5 seconds)
- **Rate limit for POST:** Not fully determined, likely similar to PUT (~50/run)
- **No universal duplicate detection:** Only checks if YOUR user ID already replied. If another admin replied, the post still shows as unreplied
- **Content truncation in __NEXT_DATA__:** Initial fetch gets truncated content. The script fetches FULL content from `GET /posts/{id}` API for each candidate

## Troubleshooting

| Problem | Solution |
|---------|----------|
| All fetches fail | Auth cookie expired — re-login and update cookie file |
| Posts show as unreplied but you already commented | Another admin commented, not you. Check SKOOL_USER_ID. |
| Comments fail to post (422) | Content too short (<20 chars) or not nested under `metadata.content` |
| Comments fail to post (403) | Must use browser `fetch()` — server-side requests blocked by CloudFront |
| Playwright can't find Chrome | Set `CHROME_PATH` or re-run `playwright install chromium` |
| `SKOOL_USER_ID not set` error | Export the env var or add it to your `.env` file |
| Cookie file not found | Create it at `~/.config/skool/cookie.txt` or set `SKOOL_COOKIE_FILE` |

## Architecture

```
┌─────────────────┐     ┌──────────────┐     ┌──────────────────┐
│  Fetch Script    │────▶│  AI Agent    │────▶│  Post Script      │
│  (skool_fetch_)  │     │  (LLM)       │     │  (skool_post_)    │
│                  │     │              │     │                  │
│  • __NEXT_DATA__ │     │  • Reads JSON│     │  • POST /posts   │
│  • Filter own    │     │  • Picks 2-3 │     │  • metadata.     │
│    posts         │     │  • Generates  │     │    content       │
│  • Check replied │     │    comments   │     │  • post_type:    │
│  • Fetch full    │     │  • Posts via  │     │    comment       │
│    content       │     │    post script│     │                  │
└─────────────────┘     └──────────────┘     └──────────────────┘
```

## Integrating with AI Agents

### With Hermes Agent

```bash
# Fetch
python skool_fetch_unreplied_posts.py --community rmrs > /tmp/posts.json

# Have Hermes read /tmp/posts.json and generate comments
# Then for each comment:
python skool_post_comment.py --group-id <id> --post-id <id> --content "..."
```

### With Claude / ChatGPT

```bash
# Pipe the JSON to your AI tool
python skool_fetch_unreplied_posts.py --community rmrs | pbcopy  # macOS
# Paste into Claude and ask: "Generate personalized comments for each post"
# Post each comment manually or via script
```

### With cron + LLM script

See `references/antonio-voice-guide.md` for the full prompt template to give your AI agent.

## References

- `references/skool-api-endpoints.md` — Complete Skool API reference (endpoints, request formats, rate limits, WAF notes)
- `references/antonio-voice-guide.md` — Full comment voice guidelines, examples, and prompt template for AI agents

## License

MIT — fork it, modify it, run it. Attribution appreciated but not required.
