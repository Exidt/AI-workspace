const composer = document.getElementById("composer");
const form = document.getElementById("composer-form");
if (composer && form) {
  composer.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (composer.value.trim()) form.requestSubmit();
    }
  });
  composer.addEventListener("input", () => {
    composer.style.height = "auto";
    composer.style.height = `${Math.min(composer.scrollHeight, 128)}px`;
  });
}

function setOpen(id, open) {
  const panel = document.getElementById(id);
  const button = document.querySelector(`[data-toggle="${id}"]`);
  if (!panel || !button) return;
  panel.hidden = !open;
  button.setAttribute("aria-expanded", open ? "true" : "false");
  const slot = button.querySelector("[data-chevron]");
  if (!slot) return;
  slot.innerHTML = open
    ? `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>`
    : `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/></svg>`;
}

document.querySelectorAll("[data-toggle]").forEach((button) => {
  button.addEventListener("click", () => {
    const id = button.getAttribute("data-toggle");
    const panel = document.getElementById(id);
    if (!panel) return;
    setOpen(id, panel.hidden);
  });
});

const menu = document.getElementById("cite-menu");
const citeButton = document.getElementById("cite-button");
const preview = document.getElementById("cite-preview");
let pending = null;

function showCite(next) {
  pending = next;
  document.getElementById("citation_message_id").value = next.messageId;
  document.getElementById("citation_text").value = next.text;
  document.getElementById("start_offset").value = String(next.start);
  document.getElementById("end_offset").value = String(next.end);
  if (preview) {
    preview.hidden = false;
    preview.querySelector("p").textContent = next.text;
  }
  if (menu) menu.hidden = true;
  composer?.focus();
}

document.addEventListener("mouseup", () => {
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed || !menu) return;
  const text = selection.toString();
  if (!text.trim()) return;
  const node = selection.anchorNode;
  const element = node && node.nodeType === 1 ? node : node && node.parentElement;
  const bubble = element && element.closest("[data-message-id]");
  if (!bubble || bubble.classList.contains("user")) return;
  const body = bubble.querySelector(".body");
  const full = body ? body.innerText : "";
  const start = full.indexOf(text);
  pending = {
    messageId: bubble.getAttribute("data-message-id"),
    text,
    start: start >= 0 ? start : 0,
    end: start >= 0 ? start + text.length : text.length,
  };
  const range = selection.getRangeAt(0).getBoundingClientRect();
  menu.hidden = false;
  menu.style.left = `${Math.max(8, range.left)}px`;
  menu.style.top = `${Math.max(8, range.bottom + 6)}px`;
});

citeButton?.addEventListener("click", () => {
  if (pending) showCite(pending);
});

document.getElementById("cite-clear")?.addEventListener("click", () => {
  pending = null;
  ["citation_message_id", "citation_text", "start_offset", "end_offset"].forEach((id) => {
    const field = document.getElementById(id);
    if (field) field.value = "";
  });
  if (preview) preview.hidden = true;
});

document.querySelectorAll("[data-reasoning-toggle]").forEach((button) => {
  button.addEventListener("click", () => {
    const panel = button.nextElementSibling;
    if (!panel) return;
    const open = panel.hidden;
    panel.hidden = !open;
    const slot = button.querySelector("[data-chevron]");
    if (slot) {
      slot.innerHTML = open
        ? `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>`
        : `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/></svg>`;
    }
  });
});

document.querySelectorAll("[data-copy]").forEach((button) => {
  button.addEventListener("click", async () => {
    const bubble = button.closest("[data-message-id]");
    const text = bubble?.querySelector(".assistant-body")?.innerText || "";
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      /* ignore */
    }
  });
});

document.querySelectorAll("[data-quote]").forEach((button) => {
  button.addEventListener("click", () => {
    const bubble = button.closest("[data-message-id]");
    const text = (bubble?.querySelector(".assistant-body")?.innerText || "").slice(0, 200);
    showCite({
      messageId: bubble.getAttribute("data-message-id"),
      text,
      start: 0,
      end: text.length,
    });
  });
});

document.getElementById("new-conference-btn")?.addEventListener("click", () => {
  const name = window.prompt("Название конференции");
  if (!name || !name.trim()) return;
  document.getElementById("conference-name").value = name.trim();
  document.getElementById("new-conference").requestSubmit();
});

document.querySelector("[data-models-trigger]")?.addEventListener("click", () => {
  const pop = document.getElementById("models-pop");
  if (pop) pop.hidden = !pop.hidden;
});
document.querySelectorAll("[data-close-models]").forEach((node) => {
  node.addEventListener("click", () => {
    const pop = document.getElementById("models-pop");
    if (pop) pop.hidden = true;
  });
});
document.querySelector("[data-disk-trigger]")?.addEventListener("click", () => {
  const pop = document.getElementById("disk-pop");
  if (pop) pop.hidden = !pop.hidden;
});
document.querySelector("[data-calendar-trigger]")?.addEventListener("click", () => {
  const pop = document.getElementById("calendar-pop");
  if (pop) pop.hidden = !pop.hidden;
});

const chatSearch = document.getElementById("chat-search");
chatSearch?.addEventListener("input", () => {
  const query = chatSearch.value.trim().toLowerCase();
  document.querySelectorAll("#feed .msg").forEach((node) => {
    const text = node.innerText.toLowerCase();
    node.hidden = Boolean(query) && !text.includes(query);
  });
});

document.querySelectorAll(".chat-row[draggable]").forEach((row) => {
  row.addEventListener("dragstart", (event) => {
    event.dataTransfer?.setData("text/chat-id", row.getAttribute("data-chat-id") || "");
  });
});

document.querySelectorAll("[data-drop]").forEach((target) => {
  target.addEventListener("dragover", (event) => {
    event.preventDefault();
    target.classList.add("drag-over");
  });
  target.addEventListener("dragleave", () => target.classList.remove("drag-over"));
  target.addEventListener("drop", (event) => {
    event.preventDefault();
    target.classList.remove("drag-over");
    const id = event.dataTransfer?.getData("text/chat-id");
    if (!id) return;
    const form = document.createElement("form");
    form.method = "post";
    form.action = `/chats/${encodeURIComponent(id)}/move`;
    const input = document.createElement("input");
    input.name = "conference_id";
    input.value = target.getAttribute("data-drop") || "";
    form.appendChild(input);
    document.body.appendChild(form);
    form.submit();
  });
});

document.querySelectorAll("[data-log-nav]").forEach((button) => {
  button.addEventListener("click", () => {
    const cards = [...document.querySelectorAll(".log-card.possible, .log-card.hallucination")];
    if (!cards.length) return;
    const current = cards.findIndex((card) => card.classList.contains("log-current"));
    const step = button.getAttribute("data-log-nav") === "prev" ? -1 : 1;
    let next = 0;
    if (current < 0) next = step > 0 ? 0 : cards.length - 1;
    else next = (current + step + cards.length) % cards.length;
    cards.forEach((card) => card.classList.remove("log-current"));
    cards[next].classList.add("log-current");
    cards[next].scrollIntoView({ block: "center" });
  });
});

const openSection = document.body.dataset.open;
if (openSection) {
  setOpen(openSection, true);
  document.querySelectorAll(`#${openSection} [data-toggle]`).forEach((button) => {
    setOpen(button.getAttribute("data-toggle"), true);
  });
}

const calData = document.getElementById("cal-data");
const calDays = calData ? JSON.parse(calData.textContent || "{}") : {};
document.querySelectorAll(".cal-cell").forEach((cell) => {
  cell.addEventListener("click", () => {
    const box = document.getElementById("cal-day");
    if (!box) return;
    const rows = calDays[cell.dataset.day] || [];
    const lines = rows.length
      ? rows.map((row) => `<a href="/chats/${encodeURIComponent(row.chatId)}#m-${encodeURIComponent(row.messageId)}">${row.title} <span>${row.count}</span></a>`).join("")
      : "<p>В этот день вопросов нет</p>";
    box.hidden = false;
    box.innerHTML = `<div class="cal-title">Чаты за ${cell.title.split(" — ")[0]}</div>${lines}`;
  });
});
