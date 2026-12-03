"""Claude API calls (server-side only; the key never reaches the browser)."""
import os

import anthropic

MODEL = "claude-haiku-5-5"
MAX_TOKENS = 1000
MAX_TOKENS_WITH_SEARCH = 2000  # search results and citations need more room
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


async def ask(system_prompt: str, user_content: str, web_search_max_uses: int = 0,
              max_tokens: int | None = None) -> dict:
    client = _get_client()
    if client is None:
        return {"text": "", "error": "ANTHROPIC_API_KEY is not configured on the server."}

    kwargs = {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "output_config": {"effort": EFFORT},
        "system": system_prompt,
    }
    if web_search_max_uses > 0:
        kwargs["max_tokens"] = MAX_TOKENS_WITH_SEARCH
        kwargs["tools"] = [web_search_tool(web_search_max_uses)]
    if max_tokens:
        kwargs["max_tokens"] = max(max_tokens, kwargs["max_tokens"])

    messages = [{"role": "user", "content": user_content}]
    content, usage = [], {"input_tokens": 0, "output_tokens": 0, "web_search_requests": 0}
    try:
        for _ in range(MAX_CONTINUATIONS + 1):
            resp = await client.messages.create(messages=messages, **kwargs)
            content.extend(resp.content)
            usage["input_tokens"] += resp.usage.input_tokens
            usage["output_tokens"] += resp.usage.output_tokens
            stu = getattr(resp.usage, "server_tool_use", None)
            usage["web_search_requests"] += getattr(stu, "web_search_requests", 0) or 0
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
    if web_search_max_uses > 0:
        out["sources"] = _sources(content)
        out["search_urls"] = _search_urls(content)
    return out
