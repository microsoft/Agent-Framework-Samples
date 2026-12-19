# Waiting delegation — delegate a wait instead of polling

A Microsoft Agent Framework agent often has to wait: for a timer to elapse,
or for a page, API or status feed to change. Polling burns model turns and
session time. This sample shows the delegation pattern:

1. The agent exposes three tools (`delegate_timer`, `delegate_watch`,
   `check_wait_job`), built with the framework's `ai_function` decorator.
2. The tools call a small `WaitingBackend` interface — the pattern, not a
   specific product, is the point of the sample.
3. `HttpWaitingBackend` is one implementation of that interface. It speaks
   JSON-RPC tool calls over HTTP to a waiting service (the example
   configuration uses the AgentCoffeeBreak endpoint). Any other service
   that can create a timer/watch job and return its result later can be
   dropped in by implementing the same three methods.
4. **Activation:** the first job a client creates needs no credentials.
   Its result returns a `client_id` / `client_secret` pair, which the
   client stores and sends with later calls. In the example configuration
   the first jobs are free of charge; check the configured service's own
   documentation for its terms.

## Run the backend half (no model needed)

```bash
python waiting_delegation.py
```

This creates a 60-second timer through the configured backend and prints
the job result, including the credentials returned by the first job.

## Use it with an agent

```python
from agent_framework import ChatAgent  # provider client of your choice
backend = HttpWaitingBackend()
agent = ChatAgent(chat_client=..., tools=make_tools(backend),
                  instructions="Delegate waits with the waiting tools "
                               "instead of polling.")
```

Set `WAITING_SERVICE_URL`, `WAITING_CLIENT_ID` and
`WAITING_CLIENT_SECRET` to point the sample at a different waiting
service or at stored credentials.

## Files

- `waiting_delegation.py` — backend interface, HTTP implementation,
  framework tools, and a model-free demo entry point.
- `requirements.txt` — the framework package, only needed for the
  agent-facing half; it uses only `requests`.
