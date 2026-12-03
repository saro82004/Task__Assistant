<<<<<<< HEAD
# Daybook — Daily Task Manager + AI Agent

A local daily planner with a task list and an AI agent. It uses Python's standard library, SQLite, and a plain HTML/CSS/JavaScript interface. No `pip install` is required.

## 1. Requirements

- Python 3.9 or newer
- Ollama installed and running (for local AI)
- A tool-calling model. This project defaults to `llama3.1:latest`.

## 2. Prepare the AI model

Open PowerShell or Command Prompt and run:

```powershell
ollama pull llama3.1
ollama list
```

Keep the Ollama application running. If it is not running automatically, start it with `ollama serve` in a terminal.

## 3. Start Daybook on Windows

Double-click `run_daybook.bat`, or run these commands from this folder:

```powershell
python app.py
```

Open **http://127.0.0.1:8000** in your browser. Keep the terminal window open while using the app. Press `Ctrl+C` in that window to stop it.

## 4. Configure the model (optional)

Copy `.env.example` to `.env` and set values if needed:

```ini
AI_BASE_URL=http://localhost:11434/v1
AI_MODEL=llama3.1:latest
HOST=127.0.0.1
PORT=8000
```

If your installed Ollama model has a different name, use the exact name shown by `ollama list`. The app also supports OpenAI-compatible cloud endpoints using `AI_API_KEY`, `AI_BASE_URL`, and `AI_MODEL`. Never share your API key.

## 5. Example AI commands

- `Add Python practice for tomorrow at 6:30 PM, high priority`
- Tasks support an optional time in addition to the due date; existing tasks are preserved when the database upgrades.
- `Add three tasks: study Java, revise SQL, and walk for 30 minutes`
- `Plan my day`
- `What tasks are overdue?`
- `Break my Python project into smaller steps`
- `Mark the SQL revision task as completed`

## 6. Data and tests

Tasks are stored in `tasks.db` in this folder. Back up this file to preserve your tasks.

Run the included tests:

```powershell
python -m unittest discover -s tests -v
```

## Troubleshooting

- **AI not connected:** Start Ollama and check `ollama list`.
- **Model not found:** Run `ollama pull llama3.1` or update `AI_MODEL` to the exact installed model name.
- **Port already in use:** Change `PORT` in `.env`, then open the matching localhost port.
- **Browser says it cannot reach Daybook:** Keep `python app.py` running and refresh the page.

The app runs locally. Do not expose its server to the public internet without adding authentication and appropriate security controls.
=======
# Task__Assistant
Daily task priority based scheduler
>>>>>>> a00076cf5406156a99fe391734d28dcf8cecbc82
