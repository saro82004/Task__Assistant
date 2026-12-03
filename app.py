"""Daybook: a personal task agent. Run with:  python app.py"""
import json
import mimetypes
import re
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agent import AgentError, make_llm, run_agent
from config import load_config
from tasks import TaskError, TaskStore

STATIC = (Path(__file__).resolve().parent / "static").resolve()
MAX_BODY = 200_000
TASK_PATH = re.compile(r"^/api/tasks/(\d+)$")


def make_handler(config, store, llm):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Daybook/1.0"

        def log_message(self, *args):  # keep the terminal quiet
            pass

        # ---- helpers -------------------------------------------------
        def send_json(self, payload, status=200):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise TaskError("That request is too large.")
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                raise TaskError("The request was not valid JSON.") from None
            if not isinstance(data, dict):
                raise TaskError("The request was not valid JSON.")
            return data

        def send_static(self, relative):
            target = (STATIC / relative).resolve()
            if STATIC not in target.parents or not target.is_file():
                return self.send_json({"error": "Not found."}, 404)
            body = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

        def handle_api(self, method):
            path = self.path.split("?", 1)[0]
            try:
                match = TASK_PATH.match(path)
                if method == "GET" and path == "/api/status":
                    status = {"ai_ready": config.ai_ready, "model": config.model,
                              "base_url": config.base_url, "provider": "Ollama" if config.is_local_ai else "Cloud AI"}
                    if config.is_local_ai:
                        try:
                            request = urllib.request.Request(config.base_url.rsplit("/v1", 1)[0].rstrip("/") + "/api/tags")
                            with urllib.request.urlopen(request, timeout=2) as response:
                                payload = json.loads(response.read())
                            installed = [item.get("name", "") for item in payload.get("models", [])]
                            status["connected"] = True
                            status["model_installed"] = config.model in installed or config.model.removesuffix(":latest") in installed
                        except (urllib.error.URLError, TimeoutError, ValueError):
                            status["connected"] = False
                            status["model_installed"] = False
                    else:
                        status["connected"] = config.ai_ready
                    return self.send_json(status)
                if method == "GET" and path == "/api/tasks":
                    return self.send_json({"tasks": store.list()})
                if method == "POST" and path == "/api/tasks":
                    data = self.read_json()
                    task = store.add(
                        data.get("title"),
                        notes=data.get("notes", ""),
                        due_date=data.get("due_date"),
                        due_time=data.get("due_time"),
                        priority=data.get("priority") or "medium",
                        parent_id=data.get("parent_id"),
                    )
                    return self.send_json({"task": task}, 201)
                if method == "PATCH" and match:
                    return self.send_json({"task": store.update(int(match.group(1)), **self.read_json())})
                if method == "DELETE" and match:
                    return self.send_json({"task": store.delete(int(match.group(1)))})
                if method == "POST" and path == "/api/chat":
                    data = self.read_json()
                    message = data.get("message")
                    if not isinstance(message, str) or not message.strip():
                        raise TaskError("Type a message first.")
                    history = data.get("history") if isinstance(data.get("history"), list) else []
                    history = [h for h in history if isinstance(h, dict)]
                    try:
                        reply, _ = run_agent(store, llm, message.strip()[:4000], history)
                    except AgentError as error:
                        # Tasks may have changed before the failure, so always send them back.
                        return self.send_json({"error": str(error), "tasks": store.list()}, 502)
                    return self.send_json({"reply": reply, "tasks": store.list()})
                return self.send_json({"error": "Not found."}, 404)
            except TaskError as error:
                return self.send_json({"error": str(error)}, 400)
            except Exception as error:  # never leak a traceback to the browser
                print("Server error:", repr(error))
                return self.send_json({"error": "Something went wrong on the server."}, 500)

        # ---- routes --------------------------------------------------
        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path.startswith("/api/"):
                return self.handle_api("GET")
            if path == "/":
                return self.send_static("index.html")
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            if path.startswith("/static/"):
                return self.send_static(path[len("/static/"):])
            return self.send_json({"error": "Not found."}, 404)

        def do_POST(self):
            self.handle_api("POST")

        def do_PATCH(self):
            self.handle_api("PATCH")

        def do_DELETE(self):
            self.handle_api("DELETE")

    return Handler


def main():
    config = load_config()
    store = TaskStore(config.db_path)
    server = ThreadingHTTPServer((config.host, config.port), make_handler(config, store, make_llm(config)))
    print(f"Daybook is running at http://{config.host}:{config.port}")
    print(f"AI model: {config.model} at {config.base_url}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
