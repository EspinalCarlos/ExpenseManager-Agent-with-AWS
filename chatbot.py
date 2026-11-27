#!/usr/bin/env python3
"""Terminal chat client for the ExpenseManager agent.

Works in two modes:

  Local  — talks to the `agentcore dev` server (default http://localhost:8083)
  Hosted — talks to the deployed AgentCore runtime endpoint

Usage:
  python3 chatbot.py                                  # local mode
  python3 chatbot.py --url http://localhost:8083     # local, other port
  python3 chatbot.py \
      --url https://<runtime-id>.us-east-1.bedrock-agentcore.amazonaws.com \
      --token <jwt>                                   # hosted mode

Flags:
  --url URL      Runtime endpoint (default http://localhost:8083)
  --token JWT    Bearer token for the hosted endpoint (CUSTOM_JWT authorizer)
  --session ID   Session ID (default: chat-<timestamp>)
  --user ID      User ID (default: local-user; hosted: use your Cognito sub)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request


def build_headers(user_id: str, session_id: str, token: str | None) -> dict:
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id": session_id,
        "X-Amzn-Bedrock-AgentCore-Runtime-Custom-User-Id": user_id,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def chat(url: str, prompt: str, headers: dict) -> str:
    body = json.dumps({"prompt": prompt}).encode()
    req = urllib.request.Request(
        f"{url.rstrip('/')}/invocations", data=body, headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read().decode()
    except urllib.error.HTTPError as e:
        return f"[HTTP {e.code}] {e.read().decode()[:200]}"
    except urllib.error.URLError as e:
        return f"[Connection error] {e.reason}"

    # Parse SSE: lines like `data: "chunk"` -> joined text
    out = []
    for line in raw.splitlines():
        if line.startswith("data:"):
            chunk = line[len("data:"):].strip()
            try:
                out.append(json.loads(chunk))
            except json.JSONDecodeError:
                out.append(chunk)
    return "".join(out) or "[empty response]"


def main():
    p = argparse.ArgumentParser(description="ExpenseManager chat client")
    p.add_argument("--url", default="http://localhost:8083")
    p.add_argument("--token", default=None, help="Bearer JWT for hosted mode")
    p.add_argument("--session", default=f"chat-{int(time.time())}")
    p.add_argument("--user", default="local-user")
    args = p.parse_args()

    headers = build_headers(args.user, args.session, args.token)
    mode = "hosted" if args.token else "local"
    print(f"ExpenseManager chatbot ({mode} → {args.url})")
    print(f"session={args.session}  user={args.user}")
    print("Type a message, or 'quit' to exit.\n")

    while True:
        try:
            prompt = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not prompt or prompt.lower() == "quit":
            break
        reply = chat(args.url, prompt, headers)
        print(f"\nagent> {reply}\n")

    print("bye!")


if __name__ == "__main__":
    sys.exit(main())
