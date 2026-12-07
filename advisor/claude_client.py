"""Claude API calls (server-side only; the key never reaches the browser)."""
import os

import anthropic

MODEL = "claude-haiku-5-5"
MAX_TOKENS = 1000
MAX_TOKENS_WITH_SEARCH = 2000  # search results, citations and fetched pages need more room
FETCH_MAX_USES = 2             # web fetches per question
FETCH_MAX_CONTENT_TOKENS = 20_000  # cap on the text of each fetched page (the tool truncates beyond it)

# Plain-language reasons shown to the user when a page could not be read (web fetch error codes).
FETCH_ERRORS = {
    "url_not_accessible": "the page didn't load (it may need a login, or the site blocked the request)",
    "url_not_allowed": "the page can't be fetched (blocked, private, or not allowed by its site)",
    "unsupported_content_type": "it isn't a web page or PDF I can read",
    "url_too_long": "the link is too long",
    "invalid_tool_input": "the link isn't valid",
    "content_too_large": "the document is too large",
    "too_many_requests": "too many page requests right now",
    "max_uses_exceeded": f"I'm limited to {FETCH_MAX_USES} pages per question",
    "unavailable": "the page reader had a temporary problem",
}
EFFORT = "low"  # Haiku 5.5 supports effort; default is medium. low = fewer thinking tokens.
MAX_CONTINUATIONS = 2  # resumes after pause_turn (server-side tool loop hit its iteration limit)

_client: anthropic.AsyncAnthropic | None = None


def _get_client() -> anthropic.AsyncAnthropic | None:
    global _client
    if _client is None and os.environ.get("ANTHROPIC_API_KEY"):
        _client = anthropic.AsyncAnthropic(timeout=60.0, max_retries=1)
    return _client


def web_search_tool(max_uses: int) -> dict:
    """Basic web search (no dynamic filtering): supported on claude-haiku-5-5, $10 per 1,000 searches."""
    return {"type": "web_search_20250305", "name": "web_search", "max_uses": max_uses}


def web_fetch_tool() -> dict:
    """Basic web fetch (no dynamic filtering, no beta header; confirmed to work on claude-haiku-5-5).
    No allowed_domains: the owner pastes arbitrary links. Page text is capped per fetch."""
    return {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": FETCH_MAX_USES,
            "max_content_tokens": FETCH_MAX_CONTENT_TOKENS}


def _sources(content) -> list[dict]:
    """Unique cited pages, in order of first citation. Citations must be shown to the user."""
    seen, out = set(), []
    for b in content:
        if b.type != "text":
            continue
        for c in getattr(b, "citations", None) or []:
            url = getattr(c, "url", None)
            if url and url not in seen:
                seen.add(url)
                out.append({"url": url, "title": getattr(c, "title", None) or url})
    return out


def _search_urls(content) -> list[str]:
    """Every page URL the web search returned (cited or not), in order."""
    seen, out = set(), []
    for b in content:
        if b.type == "web_search_tool_result" and isinstance(b.content, list):
            for r in b.content:
                url = getattr(r, "url", None)
                if url and url not in seen:
                    seen.add(url)
                    out.append(url)
    return out


def _search_errors(content) -> list[str]:
    # Web search errors don't raise: the result block's content is an error object, not a list.
    return [
        b.content.error_code
        for b in content
        if b.type == "web_search_tool_result" and not isinstance(b.content, list)
    ]


def _fetch_results(content) -> tuple[list[str], list[dict]]:
    """(urls that were read, [{url, code}] for fetches that failed). Fetch errors don't raise:
    the result block's content is an error object instead of a fetched page."""
    asked = {b.id: (getattr(b, "input", None) or {}).get("url", "")
             for b in content if b.type == "server_tool_use" and getattr(b, "name", "") == "web_fetch"}
    ok, failed = [], []
    for b in content:
        if b.type != "web_fetch_tool_result":
            continue
        r = b.content
        if getattr(r, "type", "") == "web_fetch_result":
            ok.append(getattr(r, "url", "") or asked.get(b.tool_use_id, ""))
        else:
            failed.append({"url": asked.get(b.tool_use_id, ""), "code": getattr(r, "error_code", "unavailable")})
    return ok, failed


def fetch_note(failed: list[dict]) -> str:
    """A small italic note for the answer when pages could not be read (empty if none failed)."""
    lines = []
    for f in failed:
        why = FETCH_ERRORS.get(f["code"], "it couldn't be read")
        lines.append(f"_(I couldn't read {f['url'] or 'that link'}: {why}. Please paste the text you want me to use.)_")
    return "\n".join(lines)


async def ask(system_prompt: str, user_content: str, web_search_max_uses: int = 0,
              max_tokens: int | None = None, fetch: bool = False) -> dict:
    client = _get_client()
    if client is None:
        return {"text": "", "error": "ANTHROPIC_API_KEY is not configured on the server."}

    kwargs = {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "output_config": {"effort": EFFORT},
        "system": system_prompt,
    }
    tools = []
    if web_search_max_uses > 0:
        tools.append(web_search_tool(web_search_max_uses))
    if fetch:  # only when the message has a link (api/index.py); never in Notebook runs
        tools.append(web_fetch_tool())
    if tools:
        kwargs["max_tokens"] = MAX_TOKENS_WITH_SEARCH
        kwargs["tools"] = tools
    if max_tokens:
        kwargs["max_tokens"] = max(max_tokens, kwargs["max_tokens"])

    messages = [{"role": "user", "content": user_content}]
    content, usage = [], {"input_tokens": 0, "output_tokens": 0, "web_search_requests": 0, "web_fetch_requests": 0}
    try:
        for _ in range(MAX_CONTINUATIONS + 1):
            resp = await client.messages.create(messages=messages, **kwargs)
            content.extend(resp.content)
            usage["input_tokens"] += resp.usage.input_tokens
            usage["output_tokens"] += resp.usage.output_tokens
            stu = getattr(resp.usage, "server_tool_use", None)
            usage["web_search_requests"] += getattr(stu, "web_search_requests", 0) or 0
            usage["web_fetch_requests"] += getattr(stu, "web_fetch_requests", 0) or 0
            if resp.stop_reason != "pause_turn":
                break
            # Resume: resend the paused assistant turn as-is; the API continues where it stopped.
            messages = [messages[0], {"role": "assistant", "content": resp.content}]
    except anthropic.APIStatusError as e:
        return {"text": "", "error": f"Claude API error {e.status_code}."}
    except anthropic.APIConnectionError:
        return {"text": "", "error": "Could not reach the Claude API (timeout or network)."}

    if resp.stop_reason == "refusal":
        return {"text": "", "error": "This advisor can't help with that request.", "stop_reason": "refusal"}
    text = "".join(b.text for b in content if b.type == "text").strip()
    if resp.stop_reason == "max_tokens":
        text += "\n\n_(Answer cut off at the length limit.)_"
    elif resp.stop_reason == "pause_turn":
        text += "\n\n_(Search stopped early; ask again for more.)_"
    if "max_uses_exceeded" in _search_errors(content):
        text += f"\n\n_(Reached the {web_search_max_uses}-search limit for this question.)_"

    out = {"text": text, "stop_reason": resp.stop_reason, "usage": usage}
    if fetch:
        out["fetched"], failed = _fetch_results(content)
        out["fetch_errors"] = failed
        note = fetch_note(failed)
        if note:
            out["text"] = f"{text}\n\n{note}" if text else note
    if web_search_max_uses > 0:
        out["sources"] = _sources(content)
        out["search_urls"] = _search_urls(content)
    return out
