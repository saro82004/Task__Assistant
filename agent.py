"""The task agent: a tool-calling loop over any OpenAI-compatible chat API."""
import json
import urllib.error
import urllib.request
from datetime import date

from tasks import TaskError

MAX_STEPS = 8
MAX_HISTORY = 20


class AgentError(Exception):
    """The agent could not answer; the message is safe to show to the user."""


def _tool(name, description, properties, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


_DUE = {"type": "string", "description": "Due date as YYYY-MM-DD. Empty string for no due date."}
_PRIORITY = {"type": "string", "enum": ["low", "medium", "high"]}

TOOLS = [
    _tool(
        "list_tasks",
        "List the user's tasks with their ids.",
        {"status": {"type": "string", "enum": ["open", "done", "all"]}},
        [],
    ),
    _tool(
        "add_task",
        "Create a new task, or a step of an existing task when parent_id is given.",
        {
            "title": {"type": "string"},
            "notes": {"type": "string"},
            "due_date": _DUE,
            "due_time": {"type": "string", "description": "Optional task time in 24-hour HH:MM format."},
            "priority": _PRIORITY,
            "parent_id": {"type": "integer", "description": "Id of the task this is a step of."},
        },
        ["title"],
    ),
    _tool(
        "update_task",
        "Change a task: rename it, edit notes, set due date or priority, or mark it done / not done.",
        {
            "id": {"type": "integer"},
            "title": {"type": "string"},
            "notes": {"type": "string"},
            "due_date": _DUE,
            "due_time": {"type": "string", "description": "Optional task time in 24-hour HH:MM format."},
            "priority": _PRIORITY,
            "done": {"type": "boolean"},
        },
        ["id"],
    ),
    _tool(
        "delete_task",
        "Permanently delete a task and its steps. Only when the user clearly asks to delete or remove it.",
        {"id": {"type": "integer"}},
        ["id"],
    ),
]


def system_prompt(today: date) -> str:
    return (
        "You are a personal task management agent. You manage the user's task list "
        "through the tools provided.\n"
        f"Today is {today.strftime('%A')}, {today.isoformat()}.\n"
        "Rules:\n"
        "- Call list_tasks before changing, finishing or deleting a task, to find its id. Never guess ids.\n"
        "- Turn relative dates ('tomorrow', 'next Friday') into YYYY-MM-DD.\n"
        "- If the user gives a task time, save it as due_time in 24-hour HH:MM format.\n"
        "- If the user gives several tasks at once, add each one separately.\n"
        "- When asked to plan the day, list open tasks, then propose a short ordered plan: "
        "overdue first, then due today, then high priority. Do not change tasks while planning "
        "unless asked.\n"
        "- When asked to break a task into steps, find its id with list_tasks, then add 3 to 6 "
        "small concrete steps with add_task, each with parent_id set to that task's id. "
        "Steps cannot have their own steps.\n"
        "- If a request could match several tasks, ask which one.\n"
        "- Reply briefly in plain text, without markdown, and say what you changed."
    )


def run_tool(store, name: str, args: dict):
    """Run one tool call. Returns (result, changed_tasks)."""
    try:
        if name == "list_tasks":
            return {"tasks": store.list(args.get("status") or "all")}, False
        if name == "add_task":
            task = store.add(
                args.get("title"),
                notes=args.get("notes", ""),
                due_date=args.get("due_date"),
                due_time=args.get("due_time"),
                priority=args.get("priority") or "medium",
                parent_id=args.get("parent_id"),
            )
            return {"added": task}, True
        if name == "update_task":
            changes = {k: v for k, v in args.items() if k != "id"}
            return {"updated": store.update(int(args["id"]), **changes)}, True
        if name == "delete_task":
            return {"deleted": store.delete(int(args["id"]))}, True
        return {"error": f"Unknown tool {name}."}, False
    except TaskError as error:
        return {"error": str(error)}, False
    except (KeyError, TypeError, ValueError):
        return {"error": "Invalid arguments for this tool."}, False


def run_agent(store, llm, user_message: str, history=None, today=None):
    """Answer one user message. `llm(messages, tools)` returns the assistant message dict.

    Returns (reply_text, tasks_changed).
    """
    messages = [{"role": "system", "content": system_prompt(today or date.today())}]
    for item in (history or [])[-MAX_HISTORY:]:
        if item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
            messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": user_message})

    changed = False
    for _ in range(MAX_STEPS):
        message = llm(messages, TOOLS)
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            return (message.get("content") or "").strip() or "Done.", changed
        messages.append(message)
        for call in tool_calls:
            function = call.get("function", {})
            try:
                args = json.loads(function.get("arguments") or "{}")
                if not isinstance(args, dict):
                    raise ValueError
            except ValueError:
                result, did_change = {"error": "Arguments were not valid JSON."}, False
            else:
                result, did_change = run_tool(store, function.get("name", ""), args)
            changed = changed or did_change
            messages.append(
                {"role": "tool", "tool_call_id": call.get("id"), "content": json.dumps(result)}
            )
    return "I stopped because that took too many steps. Please check your tasks and try again.", changed


def make_llm(config):
    """Build the function that talks to the AI service configured in .env."""

    def llm(messages, tools):
        if not config.ai_ready:
            raise AgentError(
                "This AI service needs a key. Add AI_API_KEY to your .env file, then restart the app."
            )
        request = urllib.request.Request(
            config.base_url.rstrip("/") + "/chat/completions",
            data=json.dumps({
                "model": config.model,
                "messages": messages,
                "tools": tools,
                "tool_choice": "auto",
                "temperature": 0.2,
                "stream": False,
            }).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {config.api_key or 'local'}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                data = json.loads(response.read())
            return data["choices"][0]["message"]
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:300]
            if error.code in (401, 403):
                raise AgentError("The AI service rejected your API key. Check AI_API_KEY in .env.")
            if error.code == 404:
                hint = f" Run: ollama pull {config.model}" if config.is_local_ai else " Check AI_MODEL in .env."
                raise AgentError(f"The model '{config.model}' was not found.{hint}")
            if error.code == 429:
                raise AgentError("The AI service is rate limiting you or you are out of credit. Try again later.")
            raise AgentError(f"The AI service returned an error ({error.code}): {detail}")
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if config.is_local_ai:
                raise AgentError("Could not reach Ollama. Open Ollama, or run `ollama serve` in a terminal, then try again.")
            raise AgentError(f"Could not reach the AI service at {config.base_url}.")
        except (KeyError, IndexError, ValueError):
            raise AgentError("The AI service sent a reply I could not read.")

    return llm
