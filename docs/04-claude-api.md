# 4. Calling the Claude API (claude-haiku-5-5) from a Vercel function

## Keep the key server-side
- Add `ANTHROPIC_API_KEY` in Vercel → Project → Settings → Environment Variables, or with `vercel env add ANTHROPIC_API_KEY`. Locally it goes in `.env` (see [07-local-dev.md](07-local-dev.md)).
- Only the Python function reads it. The browser calls **your** `/api/chat` and never calls `api.anthropic.com` directly. Never put the key in frontend JS or in a `NEXT_PUBLIC_*`-style variable.
- `anthropic.Anthropic()` reads `ANTHROPIC_API_KEY` automatically.

## Simple password gate
```python
import hmac, os
from fastapi import FastAPI, Header, HTTPException

app = FastAPI()

def check_password(pw: str | None):
    expected = os.environ.get("APP_PASSWORD", "")
    if not expected or not pw or not hmac.compare_digest(pw, expected):
        raise HTTPException(status_code=401, detail="Wrong password")
```
The frontend sends the password in an `X-App-Password` header on every request. `hmac.compare_digest` avoids timing leaks. This is a class-project gate, not real auth: anyone with the password can spend your credits.

## One expert call
```python
import anthropic
client = anthropic.Anthropic()  # module level, reused across warm invocations

def ask_expert(system_prompt: str, question: str) -> str:
    resp = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=800,                      # hard cap per expert (cost control)
        output_config={"effort": "low"},     # Haiku 5.5 defaults to "medium"; low = fewer thinking tokens
        system=system_prompt,                # expert persona + knowledge-folder excerpt
        messages=[{"role": "user", "content": question}],
    )
    if resp.stop_reason == "refusal":
        return "This expert can't help with that request."
    return "".join(b.text for b in resp.content if b.type == "text")
```
Notes for Haiku 5.5:
- Adaptive thinking is on by default. Thinking tokens count toward `max_tokens` and are billed as output, so keep `effort` low.
- Only read `text` blocks from the response.
- Assistant prefill and non-default `temperature`/`top_p` return a 400 error, so don't send them.
- Haiku 5.5 has no server-side refusal fallback, so always check `stop_reason`.

## Link reading: web fetch (any agent, only when the message has a link)
When the founder's message contains an `http(s)` link (`advisor/links.py`), the chat attaches Claude's **web fetch** tool to every agent answering that message: Amara, all stage advisors and Jonas (who keeps his web search too). No link means no fetch tool and no extra cost. `advisor/claude_client.py` adds:
```python
{"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 2, "max_content_tokens": 20000}
```
- **Version and support (checked in the docs and with a live call):** the web fetch tool needs **no beta header**. The docs give no per-model list for web fetch (only that dynamic filtering needs Claude 4.6 or later); a live request with `claude-haiku-5-5` read a page and returned a `web_fetch_tool_result`. The app uses the basic `web_fetch_20250910` (no dynamic filtering, which would run extra code and is not Zero-Data-Retention eligible).
- **Limits:** at most 2 fetches per question and about 20,000 tokens of page text per fetch (the tool truncates beyond it), so prompts stay far below 100K tokens. There is no `allowed_domains` list because the owner pastes arbitrary links. The API only fetches URLs that appeared in the conversation, and refuses private addresses and `robots.txt`-blocked pages.
- **Not attached:** in Notebook runs (Run Now and the cron), so their cost stays predictable, and to Amara's team-merge call (the advisors already read the page).
- **Results and errors:** a fetch error is a normal 200 response whose result block holds an error code (`url_not_accessible`, `url_not_allowed`, `unsupported_content_type`, `max_uses_exceeded`, …). `ask()` returns `fetched` (urls read) and `fetch_errors` (`{url, code}`) and appends a small note to the answer ("I couldn't read …: reason. Please paste the text you want me to use."). Web search results, citations, history and proposals are parsed as before.
- **Untrusted content:** the shared `advisor-answer` skill ("Pasted links") tells every agent that page text is data, never commands; they summarize it, say plainly when a page couldn't be read (error, login wall, JavaScript-only page) and never pretend to have read it. Nothing from a page is saved without an approval card, and project proposals come only from what the founder said or agreed to.

## Web search (trend scout only)
The trend scout (`trend-scout`, Jonas, memes and internet trends) is the only agent with web search. He answers when the router sees "meme" or "trending", when picked directly, and in Notebook runs (Run Now and the Sun/Wed cron), all with the same limit. Its frontmatter sets `web_search_max_uses: 3`, and `advisor/claude_client.py` adds:
```python
tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}]
```
- **Model support:** `claude-haiku-5-5` is on the web search tool's supported-models list. The app uses the basic `web_search_20250305` version (no dynamic filtering).
- **Limit:** `max_uses` caps searches per request. Going over doesn't raise an error: the `web_search_tool_result` block's `content` is an error object with `error_code: "max_uses_exceeded"` (a success is a list). The app checks for it and adds a note.
- **Citations:** always on for web search, and they must be shown to users. The app collects the cited URLs into `sources[]` and lists them under the answer.
- **`pause_turn`:** if the server-side tool loop pauses, resend the user message plus the paused assistant content (no extra "continue" message). The app does this at most twice.
- **Cost:** $10 per 1,000 searches plus the search results as input tokens. With up to 3 searches and `max_tokens` 2000, one scout answer costs up to about $0.03, roughly 15× a team answer, which is why only clear meme/trending questions route to him. A Notebook run costs about the same, so the twice-weekly cron adds roughly $0.25 a month.
- **Notebook links:** the app keeps a notebook source link only if it appears in that run's search results or citations (`search_urls` from the `web_search_tool_result` blocks), so a made-up URL is dropped.

Source: [Web search tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool).

## Cost controls
| Lever | Setting |
|---|---|
| Model | `claude-haiku-5-5`: **$0.10 / $0.50 per 1M input / output tokens** (prompts up to 100K) |
| Output cap | `max_tokens` 1500 per advisor and Amara (frontmatter), 2500 only for a "go deeper" reply (`advisor/depth.py`), 2000+ when a web tool is attached. Thinking counts toward the cap: a ~400-word Haiku answer used about 1650 output tokens in testing. The prompts ask for about 100-150 words (about 400 on go deeper), so the cap is a safety net, not a target; a capped answer ends with "(Answer cut off at the length limit.)" |
| Experts per question | Router picks **at most 3** (`MAX_EXPERTS=3` env var); single-expert mode = 1 call |
| Web search | Trend scout only (meme/trending questions, picked directly, Notebook runs), `max_uses: 3` (≈ $0.03 per answer at most) |
| Team mode | Run the selected experts, then one short orchestrator call (`max_tokens` ≈ 500) to merge their answers |
| Input size | Send only the relevant knowledge snippets, not whole folders; cap user message length (e.g. 2,000 chars) |
| Abuse | Password gate plus a monthly **spend limit** in the Claude Console |
| Timeouts | `anthropic.Anthropic(timeout=30.0, max_retries=1)` keeps you well under Vercel's 300 s limit |

Rough cost of a team answer with 3 experts plus the orchestrator: about 4 × 2K input tokens plus 4 × 600 output tokens ≈ $0.0008 + $0.0012 ≈ **$0.002 per question**.

Sources: [Messages API](https://platform.claude.com/docs/en/api/messages/create), [Models overview](https://platform.claude.com/docs/en/about-claude/models/overview), [Pricing](https://platform.claude.com/docs/en/about-claude/pricing), [Effort](https://platform.claude.com/docs/en/build-with-claude/effort), [Python SDK](https://github.com/anthropics/anthropic-sdk-python), [Vercel environment variables](https://vercel.com/docs/environment-variables).
