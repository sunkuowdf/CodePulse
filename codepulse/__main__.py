from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from pathlib import Path

from codepulse.config import ConfigError, load_config
from codepulse.hooks import HookConfigError, HookEngine, load_hooks
from codepulse.permissions import PermissionMode


def main() -> None:
    Path(".codepulse").mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(message)s",
        filename=".codepulse/debug.log",
        filemode="w",
    )

    parser = argparse.ArgumentParser(
        prog="codepulse",
        description="CodePulse — lightweight ReAct coding agent with deferred MCP loading and tiered context budgeting",
    )
    parser.add_argument(
        "--mode",
        choices=[m.value for m in PermissionMode],
        default=None,
        help="Permission mode (overrides config.yaml)",
    )
    parser.add_argument(
        "-p",
        metavar="PROMPT",
        default=None,
        help="Run non-interactively: execute the prompt and print the result to stdout",
    )
    parser.add_argument(
        "--output-format",
        choices=["text", "stream-json"],
        default="text",
        help="Output format for -p mode: 'text' (default) prints final text, 'stream-json' emits NDJSON events",
    )
    args = parser.parse_args()

    try:
        config = load_config()
    except ConfigError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    mode_str = args.mode if args.mode else config.permission_mode
    permission_mode = PermissionMode(mode_str)

    try:
        hooks = load_hooks(config.raw_hooks)
    except HookConfigError as e:
        print(f"Hook config error: {e}", file=sys.stderr)
        sys.exit(1)

    hook_engine = HookEngine(hooks) if hooks else None

    if args.p is not None:
        output_format = getattr(args, "output_format", "text")
        asyncio.run(_run_prompt(config, permission_mode, hook_engine, args.p, output_format))
        return

    from codepulse.app import CodePulseApp
    from codepulse.driver import NoAltScreenDriver

    app = CodePulseApp(
        providers=config.providers,
        permission_mode=permission_mode,
        mcp_servers=config.mcp_servers,
        hook_engine=hook_engine,
        driver_class=NoAltScreenDriver,
        sandbox_config=config.sandbox,
    )
    app.run()


async def _run_prompt(
    config,
    permission_mode: PermissionMode,
    hook_engine: HookEngine | None,
    prompt: str,
    output_format: str = "text",
) -> None:
    from codepulse.agent import (
        Agent,
        CompactNotification,
        ErrorEvent,
        LoopComplete,
        PermissionRequest,
        PermissionResponse,
        RetryEvent,
        StreamText,
        ThinkingText,
        ToolResultEvent,
        ToolUseEvent,
        TurnComplete,
        UsageEvent,
    )
    from codepulse.client import create_client, resolve_context_window
    from codepulse.conversation import ConversationManager
    from codepulse.memory.instructions import load_instructions
    from codepulse.permissions import (
        DangerousCommandDetector,
        PathSandbox,
        PermissionChecker,
        RuleEngine,
    )
    from codepulse.tools import create_default_registry
    from codepulse.tools.impl.tool_search import ToolSearchTool
    from codepulse.tools.mcp_call import McpCallTool

    is_json = output_format == "stream-json"

    def emit_json(obj: dict) -> None:
        print(json.dumps(obj, ensure_ascii=False), flush=True)

    provider = config.providers[0]
    client = create_client(provider)
    await resolve_context_window(provider)
    work_dir = os.getcwd()
    home = Path.home()

    checker = PermissionChecker(
        detector=DangerousCommandDetector(),
        sandbox=PathSandbox(work_dir),
        rule_engine=RuleEngine(
            user_rules_path=home / ".codepulse" / "permissions.yaml",
            project_rules_path=Path(work_dir) / ".codepulse" / "permissions.yaml",
            local_rules_path=Path(work_dir) / ".codepulse" / "permissions.local.yaml",
        ),
        mode=permission_mode,
    )

    instructions = load_instructions(work_dir)
    registry = create_default_registry()
    registry.register(ToolSearchTool(registry, protocol=provider.protocol))
    registry.register(McpCallTool(registry))

    agent = Agent(
        client=client,
        registry=registry,
        protocol=provider.protocol,
        work_dir=work_dir,
        permission_checker=checker,
        context_window=provider.get_context_window(),
        instructions_content=instructions,
        hook_engine=hook_engine,
    )

    mcp_manager = None
    if config.mcp_servers:
        from codepulse.mcp import MCPManager
        from codepulse.mcp.loading_strategy import decide_and_apply

        mcp_manager = MCPManager()
        mcp_manager.load_configs(config.mcp_servers)
        connect_result = await mcp_manager.register_all_tools(registry)
        for err in connect_result.errors:
            print(f"MCP warning: {err}", file=sys.stderr)
        decide_and_apply(
            registry,
            base_url=provider.base_url,
            context_window=provider.get_context_window(),
        )

    conv = ConversationManager()
    conv.add_user_message(prompt)

    start = time.monotonic()
    text_buf = ""
    total_input = 0
    total_output = 0
    tool_calls: list[dict] = []

    try:
        async for event in agent.run(conv):
            if isinstance(event, StreamText):
                text_buf += event.text
                if is_json:
                    emit_json({"type": "assistant", "text": event.text})

            elif isinstance(event, ThinkingText):
                if is_json:
                    emit_json({"type": "thinking", "text": event.text})

            elif isinstance(event, ToolUseEvent):
                tool_calls.append({"name": event.tool_name, "is_error": False})
                if is_json:
                    emit_json(
                        {
                            "type": "tool_use",
                            "tool_name": event.tool_name,
                            "tool_id": event.tool_id,
                            "args": event.arguments,
                        }
                    )

            elif isinstance(event, ToolResultEvent):
                if tool_calls:
                    tool_calls[-1]["is_error"] = event.is_error
                if is_json:
                    emit_json(
                        {
                            "type": "tool_result",
                            "tool_name": event.tool_name,
                            "tool_id": event.tool_id,
                            "output": event.output,
                            "is_error": event.is_error,
                            "elapsed": round(event.elapsed, 3),
                        }
                    )

            elif isinstance(event, UsageEvent):
                total_input = event.input_tokens
                total_output = event.output_tokens
                if is_json:
                    emit_json(
                        {
                            "type": "usage",
                            "input_tokens": event.input_tokens,
                            "output_tokens": event.output_tokens,
                        }
                    )

            elif isinstance(event, TurnComplete):
                if is_json:
                    emit_json({"type": "turn_complete", "turn": event.turn})

            elif isinstance(event, LoopComplete):
                elapsed_ms = int((time.monotonic() - start) * 1000)
                if is_json:
                    emit_json(
                        {
                            "type": "result",
                            "result": text_buf,
                            "duration_ms": elapsed_ms,
                            "num_turns": event.total_turns,
                            "tool_calls": tool_calls,
                            "usage": {
                                "input_tokens": total_input,
                                "output_tokens": total_output,
                            },
                            "stop_reason": "end_turn",
                        }
                    )
                else:
                    print(text_buf, end="", flush=True)
                break

            elif isinstance(event, ErrorEvent):
                if is_json:
                    emit_json({"type": "error", "message": event.message})
                else:
                    print(f"Error: {event.message}", file=sys.stderr, flush=True)

            elif isinstance(event, CompactNotification):
                if is_json:
                    emit_json({"type": "compact", "message": event.message})

            elif isinstance(event, RetryEvent):
                if is_json:
                    emit_json({"type": "retry", "reason": event.reason})

            elif isinstance(event, PermissionRequest):
                event.future.set_result(PermissionResponse.ALLOW)
    finally:
        if mcp_manager is not None:
            try:
                await mcp_manager.shutdown()
            except (Exception, asyncio.CancelledError):
                pass


if __name__ == "__main__":
    main()
