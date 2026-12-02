# Notes: agent-builder (Aroha Ngata)

Fetched 2026-12-02.

1. Project subagents live in `.claude/agents/` and should be checked into version control. Personal ones go in `~/.claude/agents/`. [source](https://code.claude.com/docs/en/sub-agents)
2. `name` is a unique id of at most 256 characters, with no `:`. The filename doesn't have to match, but we keep them equal. [source](https://code.claude.com/docs/en/sub-agents)
3. Claude decides when to delegate from each agent's `description`, so write it as "when to use this agent". [source](https://code.claude.com/docs/en/sub-agents)
4. If `tools` is omitted, the agent inherits every tool. If no listed entry resolves to a tool, the agent usually fails to launch. Advisors only get `Read`. [source](https://code.claude.com/docs/en/sub-agents)
5. `model` accepts `sonnet`, `opus`, `haiku`, `fable`, a full model id, or `inherit`. [source](https://code.claude.com/docs/en/sub-agents)
6. `skills` preloads each listed skill's full content into the agent at startup (the first 32 names). Use it rather than listing the `Skill` tool. [source](https://code.claude.com/docs/en/sub-agents)
7. Other useful fields: `effort`, `maxTurns`, `color`, `memory` (`user`/`project`/`local`) and `isolation: worktree`. [source](https://code.claude.com/docs/en/sub-agents)
8. Subagents can spawn subagents up to three levels deep by default. [source](https://code.claude.com/docs/en/sub-agents)
9. Claude Code warns at startup when the agents' combined descriptions exceed 15,000 tokens, so keep descriptions short. [source](https://code.claude.com/docs/en/sub-agents)
10. Project skills live at `.claude/skills/<skill-name>/SKILL.md`. `name` defaults to the directory name. [source](https://code.claude.com/docs/en/skills)
11. A skill's `description` (plus `when_to_use`) is what triggers it. The combined text is cut off at 1,536 characters in the skill listing. [source](https://code.claude.com/docs/en/skills)
12. Keep `SKILL.md` under 500 lines and move detail into supporting files (`reference.md`, `scripts/`) in the same folder. [source](https://code.claude.com/docs/en/skills)
13. A skill's body only loads when it is used, so long reference material costs almost nothing until needed. [source](https://code.claude.com/docs/en/skills)
14. Skills accept a free-form `metadata` map for your own keys. Other optional fields: `allowed-tools`, `disable-model-invocation`, `user-invocable`, `context: fork`, `paths`. [source](https://code.claude.com/docs/en/skills)
15. The app calls `claude-haiku-5-5`, the fastest current model. The advisor files set `model: haiku` to match when run inside Claude Code. [source](https://platform.claude.com/docs/en/about-claude/models/overview)
