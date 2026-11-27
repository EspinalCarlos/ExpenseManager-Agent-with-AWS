#!/usr/bin/env bash
# Chat with the local ExpenseManager agent.
# Usage: ./test.sh "I spent 45 on groceries"
#        ./test.sh (no args = interactive)

PORT="${PORT:-8083}"
SESSION="${SESSION:-my-session-1}"
USER="${USER:-user-123}"

send() {
    local prompt="$1"
    curl -s -X POST "http://localhost:$PORT/invocations" \
        -H "Content-Type: application/json" \
        -H "Accept: text/event-stream" \
        -H "X-Amzn-Bedrock-AgentCore-Runtime-Custom-User-Id: $USER" \
        -H "X-Amzn-Bedrock-AgentCore-Runtime-Session-Id: $SESSION" \
        -d "{\"prompt\": \"$prompt\"}" \
    | sed 's/^data: //; s/^"\(.*\)"$/\1/' \
    | tr -d '\n' \
    | sed 's/\\n/\n/g'
}

if [ $# -gt 0 ]; then
    send "$*"
else
    echo "ExpenseManager chat (session: $SESSION, user: $USER, port: $PORT)"
    echo "Type your message, or 'quit' to exit."
    while read -r -p "> " line; do
        [ "$line" = "quit" ] && break
        [ -z "$line" ] && continue
        send "$line"
        echo
    done
fi
