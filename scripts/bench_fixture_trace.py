"""Instrumentation confined to one disposable benchmark brain subprocess."""

import json
import os
import sys
import time
from pathlib import Path


def metrics(events, effect):
    def select(key):
        return [e[key] for e in events if key in e]

    kinds = select("route")
    statuses = select("instant_status") or select("status")
    status = statuses[-1] if statuses else "unknown"
    if status == "stopped" and len(statuses) > 1 and statuses[-2] != "done":
        status = statuses[-2]
    calls = select("images")
    return {
        "route": kinds[-1] if kinds else "unknown",
        "status": status,
        "provider_calls": len(calls),
        "screenshots_sent": sum(calls),
        "provider_ms": sum(select("elapsed_ms")),
        "provider_responses": len(select("response_ms")),
        "first_event_ms": next(iter(select("response_ms")), None),
        "provider_interrupted": sum(select("interrupted")),
        "planner_turns": len(select("turn")),
        "recovery_attempts": sum(select("retry_after_error")),
        "blocked_fallback": bool(select("blocked")),
        "false_completion": (not effect if status == "done" else None if status == "unknown" else False),
    }


def serve(trace, track):
    from freefall import cli
    from freefall.brain.loop import Brain
    from freefall.providers import openai_compatible as compat
    from freefall.providers.base import ProviderError
    from freefall.server.session import Session

    def event(**fields):
        with trace.open("a", encoding="utf8") as f:
            print(json.dumps(fields), file=f)

    start = Session.start
    instant = Session.run_instant
    plan = Session.plan
    run = Brain.run
    turn = Brain._turn
    send = compat.sse_json
    log = Session._log_instant

    async def route(self, text, mode=None, provider=None, decider=None, key=None, user=False):
        if track == "planner":
            if (mode or self.mode) != "background" or not self.target_app or not self.private_capture:
                raise ValueError("Planner evaluation requires the private fixture")
            # Use the normal explicit-provider path. The gate and executor remain unchanged.
            provider = self.cfg.provider
        return await start(self, text, mode, provider, decider, key, user)

    async def direct(self, t, intent, decider=None):
        event(route="instant." + intent.kind)
        await instant(self, t, intent, decider)
        event(status="stopped" if t.id in self.stopped else "done")

    def precise(self, kind, status, timings):
        event(instant_status=status)
        return log(self, kind, status, timings)

    async def planned(self, b, t, routine=None):
        event(route="planner" if not routine else "routine")
        await plan(self, b, t, routine)
        if t.id in self.stopped:
            event(status="stopped")

    async def execute(self, *args, **kwargs):
        result = await run(self, *args, **kwargs)
        event(status=result.status)
        return result

    async def step(self, n):
        retry = any(t.extra.get("error") or t.extra.get("verdict") == "deny" for t in self.timings if t.turn == n - 1)
        event(turn=n, retry_after_error=int(retry))
        return await turn(self, n)

    async def measured(url, *args, **kwargs):
        if track == "deterministic":
            event(blocked=True)
            raise ProviderError("Deterministic trial requires a model")
        body = kwargs["payload"]
        count = 0
        for message in body.get("messages", []):
            count += len(message.get("images", []))
            parts = message.get("content")
            if isinstance(parts, list):
                count += sum(p.get("type") == "image_url" for p in parts)
        event(images=count)
        before = time.monotonic()
        first = True
        interrupted = True
        try:
            async for item in send(url, *args, **kwargs):
                if first:
                    event(response_ms=round(1000 * (time.monotonic() - before)))
                    first = False
                yield item
            interrupted = False
        finally:
            event(interrupted=int(interrupted))
            event(elapsed_ms=round(1000 * (time.monotonic() - before)))

    async def skip_warm(self):
        # Keep load-only requests out of the trace and Strata queue.
        return None

    if os.environ.get("FREEFALL_PROVIDER", "").startswith("openai-compatible:"):
        compat.OpenAICompatibleProvider.warm = skip_warm
    Session.start = route
    Session.run_instant = direct
    Session._log_instant = precise
    Session.plan = planned
    Brain.run = execute
    Brain._turn = step
    compat.sse_json = measured
    return cli.main()


if __name__ == "__main__":
    sys.exit(serve(Path(os.environ["FF_BENCH_TRACE"]), os.environ["FF_BENCH_TRACK"]))
