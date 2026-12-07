# Claude Code documentation: hooks, permissions, subagents, project threads

Quotes backing the enforcement setup in `.claude/`. Fetched by Claude with WebFetch.

Source: https://code.claude.com/docs/en/hooks
Retrieved: 2026-12-07
> `Stop` | Yes | Prevents Claude from stopping, continues the conversation
> In addition to the common input fields, Stop hooks receive `stop_hook_active`, `last_assistant_message`, `background_tasks`, and `session_crons`. The `stop_hook_active` field is `true` when Claude Code is already continuing as a result of a stop hook.
> Claude Code applies an 8-consecutive-continuation cap: after stop hooks have continued the turn eight times in a row, Claude Code overrides the next block and ends the turn.
> `Stop`, `SubagentStop`, `TaskCompleted`, `TeammateIdle`, and a plugin's `UserPromptSubmit` hook: when stdout is blank and stderr contains `No such file` or `can't open` in any letter case, Claude Code assumes a missing script, so exit 2 is a non-blocking error.
> `${CLAUDE_PROJECT_DIR}`: the project root where the session started.

Source: https://code.claude.com/docs/en/permissions
Retrieved: 2026-12-07
> `Edit` rules apply to all built-in tools that edit files.
> `/path` | Path relative to the settings source | `Edit(/src/**/*.ts)` | `<primary working directory>/src/**/*.ts` in project settings
> Read and Edit deny rules apply to Claude's built-in file tools. In a Bash command Claude Code can analyze, they also apply to redirection targets and file commands it recognizes, such as `cat`, `head`, `tail`, `sed`, and `tee`.
> In Bash, some commands can still read or change a denied file. For example: [...] A subprocess that reads or writes files indirectly, like a Python or Node script that opens files itself

Source: https://code.claude.com/docs/en/sub-agents
Retrieved: 2026-12-07
> Each subagent starts with a fresh, isolated context window. It doesn't see your conversation history, the skills you've already invoked, or the files Claude has already read.
> Tools the subagent can use, as a comma-separated string such as `Read, Grep, Bash` or a YAML list. Inherits every tool available to subagents if omitted.

Source: https://code.claude.com/docs/en/claude-projects
Retrieved: 2026-12-07
> Cloud threads can load each repository's skills, agents, and commands. A cloud thread starts with each repository's `CLAUDE.md` instructions, but not the repositories' `.mcp.json` servers or `.claude/settings.json` hooks, permission rules, and `env`.
> Hooks in `.claude/settings.json` | Not run. To use your hooks, run the thread on your own computer

Source: https://code.claude.com/docs/en/settings
Retrieved: 2026-12-07
> `deny` and `ask` rules apply right away.
