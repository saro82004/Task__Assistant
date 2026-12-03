(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const state = { tasks: [], filter: "open", editing: null, history: [], busy: false };

  // ---------- helpers ----------
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function localISO(date) {
    const pad = (n) => String(n).padStart(2, "0");
    return date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate());
  }

  function formatTime(value) {
    const parts = value.split(":").map(Number);
    const hour = parts[0];
    const suffix = hour >= 12 ? "PM" : "AM";
    return ((hour % 12) || 12) + ":" + String(parts[1]).padStart(2, "0") + " " + suffix;
  }

  function dueLabel(due) {
    const today = new Date();
    const tomorrow = new Date(today);
    tomorrow.setDate(today.getDate() + 1);
    if (due === localISO(today)) return { text: "Today", kind: "today" };
    if (due === localISO(tomorrow)) return { text: "Tomorrow", kind: "" };
    const [y, m, d] = due.split("-").map(Number);
    const text = new Date(y, m - 1, d).toLocaleDateString(undefined, { day: "numeric", month: "short" });
    return due < localISO(today) ? { text: "Overdue · " + text, kind: "overdue" } : { text: text, kind: "" };
  }

  async function api(method, path, body) {
    let response;
    try {
      response = await fetch(path, {
        method: method,
        headers: body ? { "Content-Type": "application/json" } : {},
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch (error) {
      throw new Error("Cannot reach Daybook. Is app.py still running?");
    }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const failure = new Error(data.error || "Something went wrong.");
      failure.data = data;
      throw failure;
    }
    return data;
  }

  function showTaskError(message) {
    $("task-error").textContent = message || "";
    $("task-error").hidden = !message;
  }

  // ---------- tasks ----------
  async function loadTasks() {
    try {
      state.tasks = (await api("GET", "/api/tasks")).tasks;
      showTaskError("");
    } catch (error) {
      showTaskError(error.message);
    }
    renderTasks();
  }

  async function change(action) {
    try {
      await action();
      showTaskError("");
    } catch (error) {
      showTaskError(error.message);
    }
    await loadTasks();
  }

  function visibleTasks() {
    if (state.filter === "all") return state.tasks;
    const wantDone = state.filter === "done";
    const byId = new Map(state.tasks.map((t) => [t.id, t]));
    return state.tasks.filter((task) => {
      if (task.done === wantDone) return true;
      // Keep a task visible while any of its steps match, and a step's parent for context.
      return state.tasks.some((t) => t.parent_id === task.id && t.done === wantDone) && !byId.get(task.parent_id);
    });
  }

  function renderTasks() {
    const list = $("task-list");
    list.replaceChildren();
    const tasks = visibleTasks();
    for (const task of tasks) list.appendChild(state.editing === task.id ? editRow(task) : taskRow(task));

    $("empty").hidden = tasks.length > 0;
    $("empty").textContent =
      state.filter === "done" ? "Nothing finished yet." : "Nothing here. Add a task above or ask the agent.";

    const open = state.tasks.filter((t) => !t.done);
    const today = localISO(new Date());
    const overdue = open.filter((t) => t.due_date && t.due_date < today).length;
    const dueToday = open.filter((t) => t.due_date === today).length;
    $("summary").textContent =
      open.length + " open · " + dueToday + " due today" + (overdue ? " · " + overdue + " overdue" : "");
  }

  function taskRow(task) {
    const row = el("li", "task" + (task.done ? " is-done" : "") + (task.parent_id ? " is-step" : ""));

    const box = el("input");
    box.type = "checkbox";
    box.checked = task.done;
    box.setAttribute("aria-label", (task.done ? "Reopen " : "Finish ") + task.title);
    box.addEventListener("change", () =>
      change(() => api("PATCH", "/api/tasks/" + task.id, { done: box.checked }))
    );

    const body = el("div");
    body.appendChild(el("div", "task-title", task.title));
    if (task.notes) body.appendChild(el("div", "task-notes", task.notes));
    const meta = el("div", "task-meta");
    if (task.due_date && !task.done) {
      const due = dueLabel(task.due_date);
      meta.appendChild(el("span", "tag" + (due.kind ? " tag-" + due.kind : ""), due.text));
    }
    if (task.due_time) meta.appendChild(el("span", "tag tag-time", formatTime(task.due_time)));
    if (task.priority !== "medium") {
      meta.appendChild(el("span", "tag tag-" + task.priority, task.priority === "high" ? "High" : "Low"));
    }
    if (meta.childNodes.length) body.appendChild(meta);

    const actions = el("div", "task-actions");
    if (!task.parent_id && !task.done) {
      const split = el("button", "link", "Break down");
      split.type = "button";
      split.title = "Ask the agent to break this into steps";
      split.addEventListener("click", () => send('Break the task "' + task.title + '" (id ' + task.id + ") into steps."));
      actions.appendChild(split);
    }
    const edit = el("button", "link", "Edit");
    edit.type = "button";
    edit.addEventListener("click", () => {
      state.editing = task.id;
      renderTasks();
    });
    const remove = el("button", "link link-danger", "Delete");
    remove.type = "button";
    remove.addEventListener("click", () => {
      const hasSteps = state.tasks.some((t) => t.parent_id === task.id);
      if (!window.confirm('Delete "' + task.title + '"' + (hasSteps ? " and its steps?" : "?"))) return;
      change(() => api("DELETE", "/api/tasks/" + task.id));
    });
    actions.append(edit, remove);

    row.append(box, body, actions);
    return row;
  }

  function editRow(task) {
    const row = el("li", "task" + (task.parent_id ? " is-step" : ""));
    const form = el("form", "edit-form");
    const title = el("input");
    title.type = "text";
    title.value = task.title;
    title.maxLength = 200;
    title.required = true;
    title.setAttribute("aria-label", "Task title");
    const due = el("input");
    due.type = "date";
    due.value = task.due_date || "";
    due.setAttribute("aria-label", "Due date");
    const time = el("input");
    time.type = "time";
    time.value = task.due_time || "";
    time.setAttribute("aria-label", "Task time");
    const priority = el("select");
    priority.setAttribute("aria-label", "Priority");
    for (const value of ["low", "medium", "high"]) {
      const option = el("option", "", value[0].toUpperCase() + value.slice(1));
      option.value = value;
      option.selected = value === task.priority;
      priority.appendChild(option);
    }
    const buttons = el("div", "edit-buttons");
    const save = el("button", "btn btn-primary", "Save");
    save.type = "submit";
    const cancel = el("button", "btn", "Cancel");
    cancel.type = "button";
    cancel.addEventListener("click", () => {
      state.editing = null;
      renderTasks();
    });
    buttons.append(save, cancel);
    form.append(title, due, time, priority, buttons);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      state.editing = null;
      change(() =>
        api("PATCH", "/api/tasks/" + task.id, { title: title.value, due_date: due.value, due_time: time.value, priority: priority.value })
      );
    });
    row.append(el("span"), form);
    setTimeout(() => title.focus(), 0);
    return row;
  }

  $("add-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const body = { title: $("add-title").value, due_date: $("add-due").value, due_time: $("add-time").value, priority: $("add-priority").value };
    change(async () => {
      await api("POST", "/api/tasks", body);
      $("add-form").reset();
    });
  });

  document.querySelectorAll("[data-filter]").forEach((button) => {
    button.addEventListener("click", () => {
      state.filter = button.dataset.filter;
      document.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("is-active", b === button));
      renderTasks();
    });
  });

  // ---------- agent ----------
  function addMessage(kind, text) {
    const node = el("div", "msg msg-" + kind, text);
    $("messages").appendChild(node);
    $("messages").scrollTop = $("messages").scrollHeight;
    return node;
  }

  async function send(text) {
    text = text.trim();
    if (!text || state.busy) return;
    state.busy = true;
    $("chat-send").disabled = true;
    addMessage("user", text);
    const thinking = addMessage("thinking", "Working on it…");
    try {
      const data = await api("POST", "/api/chat", { message: text, history: state.history });
      thinking.remove();
      addMessage("agent", data.reply);
      state.history.push({ role: "user", content: text }, { role: "assistant", content: data.reply });
      state.tasks = data.tasks;
      renderTasks();
    } catch (error) {
      thinking.remove();
      addMessage("error", error.message);
      if (error.data && error.data.tasks) {
        state.tasks = error.data.tasks;
        renderTasks();
      }
    } finally {
      state.busy = false;
      $("chat-send").disabled = false;
    }
  }

  $("chat-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const text = $("chat-input").value;
    if (!text.trim() || state.busy) return;
    $("chat-input").value = "";
    send(text);
  });
  $("chat-input").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      $("chat-form").requestSubmit();
    }
  });
  document.querySelectorAll("[data-say]").forEach((button) => {
    button.addEventListener("click", () => send(button.dataset.say));
  });

  // ---------- start ----------
  $("today").textContent = new Date().toLocaleDateString(undefined, {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  });
  addMessage("agent", "Hi! Tell me what you need to do, or ask me to plan your day.");
  api("GET", "/api/status").then((s) => {
    const status = s.provider + " · " + s.model;
    $("model").textContent = s.connected
      ? status + (s.model_installed === false ? " · model not installed" : " · connected")
      : status + " · not connected";
    $("model").title = s.connected
      ? (s.model_installed === false ? "Run: ollama pull " + s.model : "AI service connection available")
      : "Start Ollama and check the model is installed.";
  }).catch(() => { $("model").textContent = "AI status unavailable"; });
  loadTasks();
})();
