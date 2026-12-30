# CodePulse

> Lightweight ReAct Coding Agent with a decoupled 5-layer architecture, deferred MCP tool loading, dual-protocol streaming (Anthropic & OpenAI), and two-tier progressive context budgeting.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-b24d2e?style=flat-square)](LICENSE)
[![Protocol: MCP](https://img.shields.io/badge/protocol-MCP-d97757?style=flat-square)](https://modelcontextprotocol.io/)

CodePulse is a terminal-native AI coding assistant built around a clean, testable ReAct execution loop. Rather than coupling tool execution, safety checks, context compaction, and provider quirks into one monolithic loop, CodePulse separates them into five explicit layers so each concern can be reasoned about, configured, and tested independently.

---

## Architecture

```text
┌──────────────────────────────────────────────────────────────────────────┐
│  L5 · Interaction & CLI / TUI                                            │
│  Textual TUI (app.py) · Headless CLI (-p text / stream-json) ·           │
│  Slash Commands (/plan, /compact, /mcp, /memory, /sandbox, /rewind)      │
├──────────────────────────────────────────────────────────────────────────┤
│  L4 · ReAct Reasoning Kernel                                             │
│  Agent Loop (agent.py) · Conversation & Pairing · Modular Prompts ·      │
│  Session Serialization & Recovery                                        │
├──────────────────────────────────────────────────────────────────────────┤
│  L3 · Metadata-Driven Tool Scheduler & Security                          │
│  ToolRegistry · Permission Modes & Rules · Dangerous Command Guard ·     │
│  PathSandbox & OS Sandbox (Seatbelt / Bubblewrap) · Hooks · FileHistory  │
├──────────────────────────────────────────────────────────────────────────┤
│  L2 · Two-Tier Progressive Context Budget & Memory                       │
│  ContextManager (micro-compact + LLM summary compaction) ·               │
│  Auto-Memory · Session Persistence · Relevance Recall · Consolidation    │
├──────────────────────────────────────────────────────────────────────────┤
│  L1 · Dual-Protocol Streaming & Deferred MCP Loading                     │
│  Unified Anthropic & OpenAI/OpenAI-compat Streaming Client ·             │
│  Adaptive MCP Loading (Eager / Native Defer / Dispatch via ToolSearch)   │
└──────────────────────────────────────────────────────────────────────────┘
```

### Core Capabilities

- **Metadata-Driven Tool Scheduling & Permissions (`codepulse/tools/`, `codepulse/permissions/`)**: Centralizes tool registration, permission modes (`default`, `acceptEdits`, `plan`, `bypassPermissions`), dangerous-command detection, path sandboxing, optional OS-level sandboxing (macOS Seatbelt / Linux Bubblewrap), result truncation, and file edit history (`/rewind`).
- **Deferred MCP Tool Loading (`codepulse/mcp/`, `ToolSearch`, `mcp_call`)**: Dynamically selects between `EAGER`, `DEFER`, and `DISPATCH` loading modes based on total tool schema footprint vs. model context window — keeping initial tool schema token overhead low in 100+ tool workspaces while preserving KV-cache prefix stability.
- **Dual-Protocol Streaming Normalization (`codepulse/client.py`)**: Unifies streaming text, thinking blocks, tool call arguments, retries, and usage accounting across both Anthropic (`messages`) and OpenAI / OpenAI-compatible endpoints, with 4-tier context-window resolution.
- **Two-Tier Progressive Context Budgeting (`codepulse/context/manager.py`)**: Prevents context blow-up in long coding sessions via lightweight tool-output micro-compaction followed by structured summary compaction while preserving critical technical state.
- **Persistent Memory, Skills & Lifecycle Hooks (`codepulse/memory/`, `codepulse/skills/`, `codepulse/hooks/`)**: Supports project instructions (`CODEPULSE.md`), session snapshots, relevance-based memory recall, extensible slash skills, and event-driven shell hooks.

---

## Project Structure

```text
codepulse/
├── __main__.py          # CLI entry point (TUI + headless -p text / stream-json)
├── app.py               # Textual terminal UI & interactive dialogs
├── agent.py             # Core ReAct loop, tool execution & event stream
├── client.py            # Unified Anthropic / OpenAI streaming client
├── config.py            # Layered YAML config loader & provider settings
├── validator.py         # Strict config schema & context-window validation
├── conversation.py      # Message state, reminders & tool-result pairing
├── prompts.py           # Priority-ordered modular system prompt sections
├── context/             # Two-tier progressive context budget & compaction
├── mcp/                 # MCP client, manager & adaptive deferred loading
├── memory/              # Auto-memory, recall, consolidation & sessions
├── permissions/         # Rule engine, dangerous command guard & path sandbox
├── sandbox/             # OS-level Seatbelt (macOS) & Bubblewrap (Linux)
├── hooks/               # Lifecycle hook engine & condition evaluators
├── skills/              # Skill loader, parser & executor
├── commands/            # Built-in slash commands & completion
├── filehistory/         # Edit snapshots for /rewind rollback
└── tools/               # File I/O, Edit/Diff, Glob, Grep, Bash, ToolSearch, MCP
tests/                   # Pytest unit & integration test suite
```

---

## Quick Start

### 1. Install

```bash
git clone https://github.com/sunkuowdf/CodePulse.git
cd CodePulse
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Configure Provider & Optional MCP Servers

```bash
cp .codepulse/config.yaml.example .codepulse/config.yaml
```

Edit `.codepulse/config.yaml` (or `~/.codepulse/config.yaml`) with your Anthropic or OpenAI-compatible provider key, or export `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`.

### 3. Run

```bash
# Launch interactive terminal UI
codepulse

# Non-interactive single-prompt execution
codepulse -p "Inspect the project structure and summarize key modules"

# Structured NDJSON event stream (for automated evaluation pipelines)
codepulse -p "Fix failing tests in tests/test_diff.py" --output-format stream-json
```

---

## Testing

```bash
pytest -v
```

---

## Roadmap

This open-source release focuses on the core single-agent Coding Agent kernel. Planned future extensions include:
- Multi-agent orchestration & parallel sub-agent delegation
- Git worktree session isolation
- SWE-bench-Live automated evaluation harness scripts

---

## Author

Built by **Kuo Sun (孙阔)** · [sunkuowdf.github.io/sunkuowdf](https://sunkuowdf.github.io/sunkuowdf/) · [GitHub](https://github.com/sunkuowdf)

## License

MIT License — see [LICENSE](LICENSE) for details.
