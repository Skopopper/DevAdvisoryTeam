"""Link-reading tests (fake Claude client, no API calls): the web fetch tool is attached only when
the message has a link, with its limits; never in Notebook runs; fetch results and errors are parsed
without disturbing web search, history or proposals."""
import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from advisor import claude_client as cc, links, notebook, storage  # noqa: E402
from tests.test_v2 import AMARA_REPLY, PW, client, fake_ask, fake_jonas, mkproject  # noqa: E402,F401

URL = "https://example.com/article"


# ---------- a fake Anthropic client ----------
def text(t):
    return NS(type="text", text=t, citations=None)


def fetch_call(tid, url):
    return NS(type="server_tool_use", id=tid, name="web_fetch", input={"url": url})


def fetch_ok(tid, url):
    return NS(type="web_fetch_tool_result", tool_use_id=tid,
              content=NS(type="web_fetch_result", url=url, content=NS(type="document")))


def fetch_err(tid, code):
    return NS(type="web_fetch_tool_result", tool_use_id=tid,
              content=NS(type="web_fetch_tool_result_error", error_code=code))


def response(content, stop="end_turn", fetches=0):
    usage = NS(input_tokens=10, output_tokens=5, server_tool_use=NS(web_search_requests=0, web_fetch_requests=fetches))
    return NS(content=content, stop_reason=stop, usage=usage)


def fake_client(monkeypatch, *responses):
    """A client whose messages.create returns the given responses in order and records its kwargs."""
    calls, queue = [], list(responses)

    async def create(**kwargs):
        calls.append(kwargs)
        return queue.pop(0)

    monkeypatch.setattr(cc, "_get_client", lambda: NS(messages=NS(create=create)))
    return calls


def run(**kw):
    return asyncio.run(cc.ask("system", "user", **kw))


# ---------- finding links ----------
def test_find_urls():
    msg = "Read (https://a.com/x), and https://b.org/y?q=1. Also https://a.com/x again, not ftp://c.com or a.com"
    assert links.find_urls(msg) == ["https://a.com/x", "https://b.org/y?q=1"]
    assert links.find_urls("no link here, just https:// and http") == []
    assert links.find_urls("") == []
    assert len(links.find_urls(" ".join(f"https://s{i}.com" for i in range(9)))) == links.MAX_URLS


# ---------- the tool definition and when it is attached (claude_client) ----------
def test_no_fetch_tool_without_the_flag(monkeypatch):
    calls = fake_client(monkeypatch, response([text("Hi.")]), response([text("Hi.")]))
    run()
    assert "tools" not in calls[0]
    run(web_search_max_uses=3)
    assert [t["name"] for t in calls[1]["tools"]] == ["web_search"]


def test_fetch_tool_has_limits_and_no_domain_list(monkeypatch):
    calls = fake_client(monkeypatch, response([text("Read it.")]))
    run(fetch=True)
    tool = calls[0]["tools"][0]
    assert tool == {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 2, "max_content_tokens": 20000}
    assert "allowed_domains" not in tool and "blocked_domains" not in tool
    assert "betas" not in calls[0] and "extra_headers" not in calls[0]   # no beta header needed


def test_jonas_keeps_search_and_gets_fetch_with_a_link(monkeypatch):
    calls = fake_client(monkeypatch, response([text("Ok.")]))
    run(web_search_max_uses=3, fetch=True)
    tools = {t["name"]: t for t in calls[0]["tools"]}
    assert tools["web_search"]["max_uses"] == 3 and tools["web_fetch"]["max_uses"] == 2


# ---------- fetch results and errors ----------
def test_successful_fetch_is_recorded_and_text_is_clean(monkeypatch):
    fake_client(monkeypatch, response([text("I'll read it. "), fetch_call("t1", URL), fetch_ok("t1", URL),
                                       text("It says hello.")], fetches=1))
    out = run(fetch=True)
    assert out["text"] == "I'll read it. It says hello." and out["fetched"] == [URL] and out["fetch_errors"] == []
    assert out["usage"]["web_fetch_requests"] == 1 and "couldn't read" not in out["text"]


@pytest.mark.parametrize("code,phrase", [
    ("url_not_accessible", "didn't load"), ("url_not_allowed", "can't be fetched"),
    ("unsupported_content_type", "isn't a web page or PDF"), ("max_uses_exceeded", "limited to 2 pages"),
    ("brand_new_code", "couldn't be read"),
])
def test_fetch_errors_become_a_plain_note(monkeypatch, code, phrase):
    fake_client(monkeypatch, response([fetch_call("t1", URL), fetch_err("t1", code),
                                       text("I couldn't open that page.")], fetches=1))
    out = run(fetch=True)
    assert out["fetched"] == [] and out["fetch_errors"] == [{"url": URL, "code": code}]
    assert URL in out["text"] and phrase in out["text"] and "paste the text" in out["text"]
    assert not out.get("error")   # an unreadable page is not an API failure


def test_error_note_even_when_claude_wrote_no_text(monkeypatch):
    fake_client(monkeypatch, response([fetch_call("t1", URL), fetch_err("t1", "url_not_accessible")]))
    assert "paste the text" in run(fetch=True)["text"]


def test_mixed_search_and_fetch_blocks_keep_search_results(monkeypatch):
    search = NS(type="web_search_tool_result", tool_use_id="s1",
                content=[NS(url="https://news.example/a", title="A")])
    cited = NS(type="text", text="Trend A. ", citations=[NS(url="https://news.example/a", title="A")])
    fake_client(monkeypatch, response([search, cited, fetch_call("t1", URL), fetch_ok("t1", URL), text("Page ok.")]))
    out = run(web_search_max_uses=3, fetch=True)
    assert out["search_urls"] == ["https://news.example/a"] and out["sources"][0]["url"] == "https://news.example/a"
    assert out["fetched"] == [URL] and out["text"] == "Trend A. Page ok."


def test_pause_turn_resumes_with_the_same_tools(monkeypatch):
    calls = fake_client(monkeypatch,
                        response([fetch_call("t1", URL)], stop="pause_turn"),
                        response([fetch_ok("t1", URL), text("Done.")], fetches=1))
    out = run(fetch=True)
    assert len(calls) == 2 and calls[1]["tools"] == calls[0]["tools"] and out["fetched"] == [URL]


def test_search_only_answers_have_no_fetch_keys(monkeypatch):
    fake_client(monkeypatch, response([text("Ok.")]))
    out = run(web_search_max_uses=3)
    assert "fetched" not in out and "fetch_errors" not in out


# ---------- through the chat API ----------
def record_ask(monkeypatch, reply="Answer."):
    """Replace the chat's Claude call, recording whether fetch was requested."""
    import api.index as idx
    seen = []

    async def _ask(system_prompt, user_content, web_search_max_uses=0, max_tokens=None, fetch=False):
        seen.append({"fetch": fetch, "content": user_content, "search": web_search_max_uses})
        t = reply(user_content) if callable(reply) else reply
        return {"text": t, "stop_reason": "end_turn"}

    monkeypatch.setattr(idx, "ask", _ask)
    return seen


def test_no_link_means_no_fetch_for_anyone(client, monkeypatch):
    seen = record_ask(monkeypatch)
    client.post("/api/chat", headers=PW, json={"message": "How should I price my app?", "mode": "auto"})
    client.post("/api/chat", headers=PW, json={"message": "What's next?", "mode": "orchestrator"})
    client.post("/api/chat", headers=PW, json={"message": "What memes are trending?", "mode": "trend-scout"})
    assert seen and not any(s["fetch"] for s in seen)


def test_a_link_attaches_fetch_to_amara_advisors_and_jonas(client, monkeypatch):
    seen = record_ask(monkeypatch)
    for mode in ("orchestrator", "revenue-advisor", "trend-scout"):
        client.post("/api/chat", headers=PW, json={"message": f"Read {URL} and tell me what you think", "mode": mode})
    assert [s["fetch"] for s in seen] == [True, True, True]
    assert seen[2]["search"] == 3   # Jonas keeps his search


def test_team_merge_does_not_fetch_again(client, monkeypatch):
    seen = record_ask(monkeypatch, lambda c: "Plan." if "<advisor_answers>" in c else "input")
    q = f"Should I add ads with AdMob or a paywall, and how do I write the store description for launch? {URL}"
    body = client.post("/api/chat", headers=PW, json={"message": q, "mode": "team"}).json()
    n = len(body["answers"])
    assert n >= 2 and all(s["fetch"] for s in seen[:n]) and seen[n]["fetch"] is False


def test_unreadable_page_note_is_shown_and_saved_with_history_and_proposals_intact(client, monkeypatch):
    import api.index as idx
    proj = mkproject(stage=1)
    note = cc.fetch_note([{"url": URL, "code": "url_not_accessible"}])

    async def _ask(system_prompt, user_content, web_search_max_uses=0, max_tokens=None, fetch=False):
        return {"text": AMARA_REPLY + "\n\n" + note, "stop_reason": "end_turn", "fetched": [],
                "fetch_errors": [{"url": URL, "code": "url_not_accessible"}]}

    monkeypatch.setattr(idx, "ask", _ask)
    body = client.post("/api/chat", headers=PW, json={"message": f"Is this ok? {URL}", "mode": "orchestrator",
                                                      "project_id": proj["id"]}).json()
    amara = body["answers"][0]
    assert "paste the text" in amara["content"] and "<project_update>" not in amara["content"]
    assert [p["field"] for p in amara["proposals"]] == ["stage", "deadlines"]      # proposals still work
    conv = client.get(f"/api/conversations/{body['conversation_id']}", headers=PW).json()
    assert "paste the text" in conv["messages"][1]["content"] and len(conv["messages"][1]["proposals"]) == 2


def test_page_text_never_creates_proposals_or_ideas_by_itself(client, monkeypatch):
    """Even if a fetched page tricks an advisor into writing a project_update, only Amara's block counts,
    and it is only a pending card: nothing is saved until the owner approves."""
    proj = mkproject(stage=1)
    fake_ask(monkeypatch, AMARA_REPLY)
    body = client.post("/api/chat", headers=PW, json={"message": f"How should I price my app? {URL}", "mode": "revenue-advisor",
                                                      "project_id": proj["id"]}).json()
    assert "proposals" not in body["answers"][0] and storage.list_proposals() == []
    assert storage.get_project_by_id(proj["id"])["stage"] == 1 and storage.list_ideas() == []


# ---------- Notebook runs never fetch ----------
def test_notebook_runs_never_attach_fetch(monkeypatch):
    seen = []

    async def _ask(system_prompt, user_content, web_search_max_uses=0, max_tokens=None, fetch=False):
        seen.append({"fetch": fetch, "search": web_search_max_uses, "content": user_content})
        return {"text": '{"trends": [{"title": "T", "why": "w", "status": "new", "sources": ["https://a.example/x"]}]}',
                "stop_reason": "end_turn", "search_urls": ["https://a.example/x"], "sources": []}

    monkeypatch.setattr(cc, "ask", _ask)
    asyncio.run(notebook.run("manual"))
    asyncio.run(notebook.run("scheduled"))
    assert len(seen) == 2 and all(s["fetch"] is False and s["search"] == 3 for s in seen)


def test_notebook_run_ignores_links_in_its_own_prompt(monkeypatch):
    """Earlier entries may hold links in their sources; the prompt only lists titles, and fetch stays off."""
    storage.add_notebook_entry("manual", [{"title": "Old", "why": "w", "status": "new", "sources": [URL]}])
    seen = []
    fake_jonas(monkeypatch, record=seen)
    asyncio.run(notebook.run("manual"))
    assert URL not in seen[0]["content"]
