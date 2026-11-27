# ExpenseManager Agent with AWS

A personal expense manager agent built on Amazon Bedrock AgentCore and the
Strands Agent SDK. You chat with it in plain language; it records your
expenses and tracks your monthly budget.

## What it does

- **Records expenses** — say "I spent 45 on groceries" and it logs the
  amount, category, and description
- **Tracks budget** — asks about your budget and it reports total spent,
  remaining amount, and a per-category breakdown
- **Warns when over budget** — every recorded expense is checked against a
  $2,000 monthly budget; it warns when you cross it and when you drop below
  10% remaining
- **Remembers you** — uses AgentCore Memory with per-user sessions, so
  conversation context and user facts persist across invocations

## Architecture

```
┌────────────┐     POST /invocations      ┌──────────────────────────┐
│  chatbot   │ ─────────────────────────► │  AgentCore Runtime        │
│  (chat.py  │                            │  (Strands Agent)          │
│  or curl)  │                            │                          │
└────────────┘                            │  tools:                  │
                                          │  - add_expense           │
                                          │  - budget_status         │
                                          └───────────┬──────────────┘
                                                      │
                          ┌───────────────────────────┼─────────────────┐
                          ▼                           ▼                 ▼
                  Bedrock (Claude)          AgentCore Memory    AgentCore Gateway
                  (model)                   (sessions)         (extra tools)
```

- **Runtime** — `app/ExpenseManager/main.py` serves the AgentCore HTTP contract
- **Model** — Claude via Bedrock (`model/load.py`)
- **Memory** — per-user facts and session summaries (`memory/session.py`)
- **Gateway** — MCP client for runtime-added tools (`mcp_client/client.py`)
- **Auth** — Cognito CUSTOM_JWT authorizer; user identity extracted from the
  Bearer token, with a custom header fallback

## Repository layout

```
├── app/ExpenseManager/     # the agent runtime code
│   ├── main.py             # entrypoint: tools + agent + HTTP server
│   ├── model/load.py       # Bedrock model loader
│   ├── memory/session.py   # AgentCore Memory session manager
│   ├── mcp_client/client.py# Gateway MCP client
│   └── pyproject.toml      # dependencies
├── agentcore/              # AgentCore project (runtimes, memory, gateway)
│   ├── agentcore.json      # infrastructure definition
│   └── cdk/                # CDK stack that deploys it
├── chatbot.py              # terminal chat client (local + hosted)
├── test.sh                 # quick curl-based test script
├── LICENSE                 # MIT
└── THIRD_PARTY_LICENSES    # notices for AWS and other dependencies
```

## Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- [AgentCore CLI](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/getting-started.html)
- An AWS account with Bedrock model access
- Node.js 18+ (for the CDK stack, used on deploy)

## Run locally

1. Install dependencies:

   ```bash
   cd app/ExpenseManager
   uv sync
   ```

2. Start the dev server (from `agentcore/`):

   ```bash
   cd ../../agentcore
   agentcore dev
   ```

   Note the port it prints (e.g. `8083`).

3. Chat with it, in another terminal:

   ```bash
   # using the chatbot client
   python3 chatbot.py --url http://localhost:8083

   # or the test script (one-shot)
   ./test.sh "I spent 45 on groceries"

   # or raw curl
   curl -X POST http://localhost:8083/invocations \
     -H "Content-Type: application/json" \
     -H "Accept: text/event-stream" \
     -H "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id: s1" \
     -H "X-Amzn-Bedrock-AgentCore-Runtime-Custom-User-Id: me" \
     -d '{"prompt": "I spent 45 on groceries"}'
   ```

## Deploy to AWS

```bash
cd agentcore
agentcore deploy
```

The CLI builds the CDK stack, zips the runtime, and provisions the runtime,
memory, and gateway in your AWS account. The deploy prints the runtime's
endpoint URL.

## Chat with the hosted agent

```bash
python3 chatbot.py \
  --url https://<your-runtime-endpoint> \
  --token <cognito-jt> \
  --user <your-cognito-sub>
```

The `--token` is a JWT from the Cognito user pool the runtime is configured
to accept (see `authorizerConfiguration` in `agentcore/agentcore.json`).

## Notes

- Expenses are stored in memory for the lifetime of the runtime process;
  restarts reset them. Persistent storage (e.g. DynamoDB) is a natural next
  step — see the commented example in `agentcore/cdk/lib/cdk-stack.ts`.
- `AGENTCORE_GATEWAY_MY_GATEWAY_URL` and `MEMORY_SHAREDMEMORY_ID` are injected
  by AgentCore at deploy time; locally, add them to `agentcore/.env.local`
  (gitignored) if you want those features during dev.

## License

MIT — see [LICENSE](LICENSE). Third-party notices in
[THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES).
