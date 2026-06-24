# Skool API Endpoint Reference

Discovered through browser inspection, Playwright probing, and live testing (May-June 2026).

## Base URL
```
https://api2.skool.com/
```

## Authentication
- Cookie-based: `auth_token=<jwt>` from `set-cookie` header on login
- Login: `POST /auth/login` with `{"email":"...","password":"..."}`
- Required headers: `Origin: https://www.skool.com`, `Referer: https://www.skool.com/`
- Cookie file: Store as `auth_token=VALUE` in a file (see `.env.example`)

## CloudFront WAF Notes
- **GET requests:** Work from anywhere (curl, urllib, browser) with auth cookie
- **POST/PUT requests:** Blocked from non-browser clients (curl returns 403)
- **Browser fetch() with `credentials: 'include'`:** Works for POST/PUT but rate-limited at ~50 requests
- **CORS preflight:** PUT with `Content-Type: application/json` from `www.skool.com` to `api2.skool.com` triggers OPTIONS preflight that CloudFront blocks

## Endpoints

### Self / User
```
GET  /self                                    # Current user info
GET  /self/chat-channels?unread-only=true     # Unread DM channels
POST /self/sync-unread-notification-count     # Notification sync
```

### Posts
```
GET  /posts/{post_id}                         # Post details (metadata.upvotes = like count)
PUT  /posts/{post_id}/vote                    # Upvote toggle: {"old":"","new":"up"} or {"old":"up","new":""}
```

Post metadata fields (from `GET /posts/{id}`):
- `metadata.upvotes` — like count (int)
- `metadata.comments` — comment count (int, actual comments loaded separately)
- `metadata.title` — post title
- `metadata.content` — post body (markdown-like with `[ul][li]` tags)
- `metadata.pinned` — 0 or 1
- `metadata.lastCommentId` — most recent comment UUID
- `metadata.myView` — view timestamp (client-hydrated only)
- `metadata.myVote` — "up" if voted, null/absent if not (client-hydrated only, NOT in API response)

### Channels / DMs
```
GET  /channels/{channel_id}/messages?after=1&limit=30   # Read messages
POST /channels/{channel_id}/messages?ct=web             # Send message
GET  /users/{user_id}                                    # User profile
```

### Next.js Data Endpoint (for pagination)
```
GET  /_next/data/{buildId}/{slug}.json?c=&fl=&p={page}&group={slug}
```
- `buildId` — extracted from HTML: `re.search(r'"buildId":"([^"]+)"', html)`
- `slug` — community URL slug (rmrs, bos, watch-lover)
- `page` — page number (1-based)
- Returns: `{pageProps: {postTrees: [...], page: N, total: N}}`
- Works with plain urllib + cookie (GET only)
- Each page returns 30-33 posts
- Does NOT include `myVote` field

### Community Group IDs
| Community | Slug | Group ID |
|-----------|------|----------|
| RMRS | rmrs | dc483cb4b9ed4236b442301fc284c180 |
| BOS | bos | 0c60dc308ee84090a5ee3e41ce349cd8 |
| Watch Lover | watch-lover | be4f82e80840412a838c81b4967fda9a |
| 10K Club | 10k-club | 629ef85bedb248678f83b57179ab4481 |
| HWP | hwp | 9cbbc9d7d335406e92626c0be16f07de |

## Comment Endpoints (DISCOVERED June 2026)

Comments in Skool are just posts with `post_type: "comment"`. The same vote endpoint works!

### Fetch Comments
```
GET  /posts/{post_id}/comments?group-id={group_id}&limit=30
```
- `group-id` parameter is REQUIRED (with hyphen, NOT camelCase)
- Max `limit` is 30 (50+ returns 400 "invalid limit")
- Returns: `{"post_tree": {"children": [{"post": {...}}]}, "last": <cursor>}`
- Each comment is a full post object with: `id`, `metadata` (content, upvotes, action), `user`, `post_type: "comment"`, `parent_id`, `root_id`
- Pagination with `after=<cursor>` may not work reliably — returns same first page in tests
- `myVote` NOT available in API response (only client-hydrated in browser modal)
- `metadata.upvotes` shows total like count

### Vote on Comment (SAME as post voting!)
```
PUT  /posts/{comment_id}/vote
Body: {"old":"","new":"up"}     # Like a comment
Body: {"old":"up","new":""}     # Unlike a comment
```
- Returns 200 OK (empty body)
- IDEMPOTENT — calling like on already-liked comment returns 200
- Same CloudFront WAF restrictions apply (must use browser `fetch()`)
- Same rate limit applies (~50 votes per session)

### Create Comment (DISCOVERED June 2026)
```
POST /posts
Body: {
  "metadata": {"content": "Your comment text"},
  "group_id": "<group_id>",
  "parent_id": "<post_id>",
  "root_id": "<post_id>",
  "post_type": "comment"
}
```
- Content MUST be nested under `metadata.content` (top-level `content` returns 422 "too short")
- Minimum comment length: ~20 characters (exact threshold not determined)
- Returns 200 with full post object including `id`, `metadata.content`, `user`
- Same CloudFront WAF restrictions (must use browser `fetch()`)
- Likely shares the same ~50 request rate limit per session
- Discovery: `POST /posts/{id}/comments` returned 405 (exists but wrong method); all `/comments/*` variants 404

### Previously attempted (all 404)
The following were tried and returned 404:
- `GET /comments/{id}`
- `PUT /comments/{id}/vote`
- `PUT /comments/{id}/like`
- `PUT /posts/{post_id}/comments/{comment_id}/vote`
- Various other `/comments/*` patterns

**Key insight:** Since comments ARE posts (`post_type: "comment"`), the post voting endpoint
works transparently. No separate comment vote endpoint exists or is needed.
