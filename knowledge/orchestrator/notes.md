# Notes: orchestrator (Amara Okafor)

Fetched 2026-12-02. Facts for routing questions and merging answers cheaply.

1. The app's model id is `claude-haiku-5-5`, listed as the fastest current model. [source](https://platform.claude.com/docs/en/about-claude/models/overview)
2. Haiku 5.5 has a 1M-token context window, 128K max output tokens, and a June 2026 knowledge cutoff. [source](https://platform.claude.com/docs/en/about-claude/models/overview)
3. Haiku 5.5 uses adaptive thinking by default, with default effort `medium`. [source](https://platform.claude.com/docs/en/about-claude/models/overview)
4. Price: $0.10 per million input tokens (prompts up to 100K tokens; $0.50 above that) and $0.50 per million output tokens. [source](https://platform.claude.com/docs/en/about-claude/pricing)
5. Prompt caching: a 5-minute cache write costs 1.25x the input price, a 1-hour write 2x, and a cache read 0.1x on most models. Useful if expert prompts become long. [source](https://platform.claude.com/docs/en/about-claude/pricing)
6. The Batch API halves input and output prices, but it is asynchronous, so it doesn't suit live chat. [source](https://platform.claude.com/docs/en/about-claude/pricing)
7. Effort trades thoroughness against token use. Values are `low`, `medium`, `high`, `xhigh` and `max`, sent as `output_config={"effort": "low"}`. [source](https://platform.claude.com/docs/en/build-with-claude/effort)
8. At lower effort Claude can skip thinking entirely on simple problems, which suits routing and short merges. [source](https://platform.claude.com/docs/en/build-with-claude/effort)
9. `max_tokens` is a hard limit on total output, thinking included, even when the thinking isn't returned. [source](https://platform.claude.com/docs/en/build-with-claude/effort)
10. The system prompt (the agent file body) goes in the top-level `system` parameter, not in `messages`. [source](https://platform.claude.com/docs/en/api/messages/create)
11. `stop_reason` values: `end_turn`, `max_tokens` (the answer was cut off), `stop_sequence`, `tool_use`, `pause_turn`, `refusal` and `model_context_window_exceeded`. Check it before merging an advisor's answer. [source](https://platform.claude.com/docs/en/api/messages/create)
12. The response's `usage` object reports billing and rate-limit usage. Log it to track cost per team answer. [source](https://platform.claude.com/docs/en/api/messages/create)
13. Claude Code decides when to delegate from each agent's `description`, so keep the advisor descriptions distinct; the router relies on the same split. [source](https://code.claude.com/docs/en/sub-agents)
