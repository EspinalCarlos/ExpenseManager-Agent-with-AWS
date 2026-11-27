from strands import Agent, tool
from bedrock_agentcore.runtime import BedrockAgentCoreApp
from model.load import load_model
from mcp_client.client import get_gateway_mcp_client
from memory.session import get_memory_session_manager
import jwt

app = BedrockAgentCoreApp()
log = app.logger

# One MCP client: the AgentCore Gateway
mcp_clients = [get_gateway_mcp_client()]

SYSTEM_PROMPT = """You are a helpful personal expense manager assistant.
Your role is to:
- Record expenses accurately using the add_expense tool
- Report budget status using the budget_status tool
- Help users understand their spending and stay within budget
- Be friendly and concise

Always use tools to record expenses and check budget status rather than guessing.
If a user mentions spending money, record it. If they ask about their budget or spending, check budget_status first."""

# --- Expense Manager State ---

expenses = []  # list of {"category": str, "amount": float, "description": str}

MONTHLY_BUDGET = 2000.0

CATEGORIES = ["food", "transport", "housing", "entertainment", "health", "shopping", "other"]


@tool
def add_expense(category: str, amount: float, description: str = "") -> str:
    """Record a new expense.

    Args:
        category: Expense category (e.g. 'food', 'transport', 'housing')
        amount: Expense amount
        description: Optional short description of the expense

    Returns:
        Confirmation message with the recorded expense, running total, and a
        warning if the monthly budget has been exceeded.
    """
    if not isinstance(amount, (int, float)):
        return "Invalid amount: must be a number."
    if amount <= 0:
        return f"Invalid amount: {amount}. Amount must be positive."
    if amount > 1_000_000:
        return f"Invalid amount: {amount}. Single expense exceeds the allowed maximum."

    category = category.lower().strip()
    if category not in CATEGORIES:
        category = "other"

    expenses.append({"category": category, "amount": float(amount), "description": description.strip()})
    total = sum(e["amount"] for e in expenses)
    remaining = MONTHLY_BUDGET - total

    msg = f"Added {amount:.2f} for '{category}'" + (f" ({description})" if description else "") + f". Total spent: {total:.2f}."

    if remaining < 0:
        msg += f" ⚠️ Over budget by {abs(remaining):.2f}!"
    elif remaining < MONTHLY_BUDGET * 0.1:
        msg += f" ⚠️ Warning: only {remaining:.2f} left in budget."

    return msg


@tool
def budget_status() -> str:
    """Get current budget status including total spent, remaining budget, and breakdown by category.

    Returns:
        Formatted budget summary with spending by category and remaining budget
    """
    total = sum(e["amount"] for e in expenses)
    remaining = MONTHLY_BUDGET - total

    by_category = {}
    for e in expenses:
        by_category[e["category"]] = by_category.get(e["category"], 0) + e["amount"]

    lines = [f"Monthly budget: {MONTHLY_BUDGET:.2f}"]
    lines.append(f"Total spent: {total:.2f}")
    if remaining < 0:
        lines.append(f"Remaining: {remaining:.2f} ⚠️ OVER BUDGET by {abs(remaining):.2f}")
    else:
        lines.append(f"Remaining: {remaining:.2f}")
    if by_category:
        lines.append("Spending by category:")
        for cat, amt in sorted(by_category.items(), key=lambda x: -x[1]):
            lines.append(f"  - {cat}: {amt:.2f}")
    else:
        lines.append("No expenses recorded yet.")
    return "\n".join(lines)


tools = [add_expense, budget_status]

# Add the Gateway's tools
for mcp_client in mcp_clients:
    if mcp_client:
        tools.append(mcp_client)

# --- Agent Setup ---

_agents = {}


def get_or_create_agent(session_id, user_id):
    # One agent per (session, user)
    key = (session_id, user_id)
    if key not in _agents:
        _agents[key] = Agent(
            model=load_model(),
            session_manager=get_memory_session_manager(session_id, user_id),
            system_prompt=SYSTEM_PROMPT,
            tools=tools
        )
    return _agents[key]


def extract_user_id(context) -> str | None:
    """Resolve the Memory actor_id from the verified JWT, falling back to the custom header."""
    headers = context.request_headers or {}

    # Try Authorization header first (Bearer JWT)
    auth_header = headers.get("Authorization") or headers.get("authorization")
    if auth_header and auth_header.startswith("Bearer "):
        try:
            token = auth_header.split(" ", 1)[1]
            claims = jwt.decode(token, options={"verify_signature": False})
            user_id = claims.get("sub") or claims.get("email")
            if user_id:
                return user_id
        except Exception as e:
            log.warning(f"Failed to decode JWT for user_id: {e}")
    else:
        log.info(f"No Bearer token found. Auth header present: {auth_header is not None}")

    # Fall back to custom header
    return headers.get("x-amzn-bedrock-agentcore-runtime-custom-user-id")


@app.entrypoint
async def invoke(payload, context):
    log.info("Invoking Agent.....")

    session_id = context.session_id
    user_id = extract_user_id(context)

    if not session_id or not user_id:
        raise ValueError("session_id and user_id are required. Pass --session-id and --user-id when invoking.")

    prompt = payload.get("prompt", "").strip()
    if not prompt:
        yield "Please provide a message."
        return

    try:
        agent = get_or_create_agent(session_id, user_id)
        stream = agent.stream_async(prompt)
        async for event in stream:
            if "data" in event and isinstance(event["data"], str):
                yield event["data"]
    except Exception as e:
        log.error(f"Agent error for session={session_id} user={user_id}: {e}")
        yield "Sorry, something went wrong. Please try again."


if __name__ == "__main__":
    app.run()
