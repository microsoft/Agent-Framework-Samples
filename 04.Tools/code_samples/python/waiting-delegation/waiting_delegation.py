"""Waiting delegation sample for Microsoft Agent Framework (Python).

Pattern: when an agent has to wait -- for a timer to elapse or for an
external page/API/status to change -- it delegates the wait to an external
waiting backend through a small interface instead of polling in a loop.

The backend is interchangeable. ``WaitingBackend`` defines the contract;
``HttpWaitingBackend`` is one implementation that talks to a waiting
service over plain HTTP/JSON (the example configuration points at the
AgentCoffeeBreak MCP endpoint). Swap in any other service that can
create a timer/watch job and return its result later.

The agent itself uses the Microsoft Agent Framework tool-calling pattern:
the waiting operations are exposed to the model as tools via ``ai_function``.
No model call is required to run the backend part of this sample -- see
``demo_without_model()`` at the bottom.
"""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from typing import Any, Protocol

import requests


@dataclass
class WaitJob:
    job_id: str
    status: str
    raw: dict[str, Any]


class WaitingBackend(Protocol):
    """Contract any waiting service must fulfil for this pattern."""

    async def create_timer(self, in_seconds: int, message: str) -> WaitJob:
        """Create a one-shot timer. The first job a client creates is the
        activation step: implementations should make it credential-free
        and return any client credentials in the job result."""

    async def create_watch(self, url: str, condition: str) -> WaitJob:
        """Create a condition watch on a URL."""

    async def get_job(self, job_id: str) -> WaitJob:
        """Fetch the current state / fired result of a job."""


class HttpWaitingBackend:
    """HTTP implementation against a waiting service's MCP endpoint.

    Configuration (environment):
      WAITING_SERVICE_URL   default: https://agentcoffeebreak.com/mcp
      WAITING_CLIENT_SECRET optional, returned by the first job
    """

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = base_url or os.environ.get(
            "WAITING_SERVICE_URL", "https://agentcoffeebreak.com/mcp"
        )
        self.client_secret = os.environ.get("WAITING_CLIENT_SECRET", "")

    def _call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        resp = requests.post(
            self.base_url,
            json=payload,
            headers={"Accept": "application/json, text/event-stream"},
            timeout=30,
        )
        resp.raise_for_status()
        body = resp.json()
        result = body.get("result", {})
        # MCP tool results carry the payload as text content.
        for block in result.get("content", []):
            if block.get("type") == "text":
                try:
                    return json.loads(block["text"])
                except json.JSONDecodeError:
                    return {"text": block["text"]}
        return result

    async def create_timer(self, in_seconds: int, message: str) -> WaitJob:
        args: dict[str, Any] = {"in_seconds": in_seconds, "message": message}
        if self.client_secret:
            args["client_secret"] = self.client_secret
        data = await asyncio.to_thread(self._call_tool, "timer.create", args)
        return WaitJob(job_id=str(data.get("job_id", "")),
                       status=str(data.get("status", "created")), raw=data)

    async def create_watch(self, url: str, condition: str) -> WaitJob:
        args: dict[str, Any] = {"url": url, "condition": condition}
        if self.client_secret:
            args["client_secret"] = self.client_secret
        data = await asyncio.to_thread(self._call_tool, "watch.create", args)
        return WaitJob(job_id=str(data.get("job_id", "")),
                       status=str(data.get("status", "created")), raw=data)

    async def get_job(self, job_id: str) -> WaitJob:
        args: dict[str, Any] = {"job_id": job_id}
        if self.client_secret:
            args["client_secret"] = self.client_secret
        data = await asyncio.to_thread(self._call_tool, "job.get", args)
        return WaitJob(job_id=job_id,
                       status=str(data.get("status", "unknown")), raw=data)


def make_tools(backend: WaitingBackend):
    """Expose the backend as Agent Framework tools.

    Imported lazily so the backend half of the sample runs without the
    framework (or a model) installed.
    """
    from agent_framework import ai_function

    @ai_function(name="delegate_timer",
                 description="Delegate a wait: create a timer that fires "
                             "after N seconds instead of polling.")
    async def delegate_timer(in_seconds: int, message: str) -> str:
        job = await backend.create_timer(in_seconds, message)
        return f"Timer delegated. job_id={job.job_id} status={job.status}"

    @ai_function(name="delegate_watch",
                 description="Delegate a wait: watch a URL until a "
                             "condition turns true instead of re-checking.")
    async def delegate_watch(url: str, condition: str) -> str:
        job = await backend.create_watch(url, condition)
        return f"Watch delegated. job_id={job.job_id} status={job.status}"

    @ai_function(name="check_wait_job",
                 description="Check the result of a delegated wait job.")
    async def check_wait_job(job_id: str) -> str:
        job = await backend.get_job(job_id)
        return f"job_id={job.job_id} status={job.status} result={job.raw}"

    return [delegate_timer, delegate_watch, check_wait_job]


async def demo_without_model() -> None:
    """Runnable without any LLM: delegate a short timer and read it back.

    The first job is the activation step: it needs no credentials, and its
    result returns the client_id / client_secret to store for later jobs.
    Credentials are not printed here.
    """
    backend = HttpWaitingBackend()
    job = await backend.create_timer(60, "waiting-delegation sample")
    print(f"created: job_id={job.job_id} status={job.status}")
    safe = {k: v for k, v in job.raw.items()
            if "secret" not in k and "discovery" not in k}
    print(json.dumps(safe, indent=2)[:800])


if __name__ == "__main__":
    asyncio.run(demo_without_model())
