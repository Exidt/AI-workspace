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
  if (open) panel.querySelectorAll("[data-cap]").forEach(ensureCap);
  const slot = button.querySelector("[data-chevron]");
  if (!slot) return;
  slot.innerHTML = open
    ? `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>`
    : `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/></svg>`;
}

const CAP_ROWS = 7;

function capUpdate(wrap) {
  const body = wrap.querySelector("[data-cap-body]");
  const foot = wrap.querySelector("[data-cap-foot]");
  if (!body || !foot) return;
  const items = Array.from(body.children).filter((node) => node.nodeType === 1);
  if (items.length <= CAP_ROWS) {
    body.style.maxHeight = "";
    body.dataset.capH = "";
    body.classList.remove("is-all");
    foot.hidden = true;
    return;
  }
  const first = items[0].getBoundingClientRect();
  const last = items[CAP_ROWS - 1].getBoundingClientRect();
  const height = Math.ceil(last.bottom - first.top);
  body.dataset.capH = String(height);
  body.style.maxHeight = `${height}px`;
  foot.hidden = false;
  capSync(wrap);
}

function capSync(wrap) {
  const body = wrap.querySelector("[data-cap-body]");
  const foot = wrap.querySelector("[data-cap-foot]");
  const more = wrap.querySelector("[data-cap-more]");
  const all = wrap.querySelector("[data-cap-all]");
  if (!body || !more) return;
  const expanded = body.classList.contains("is-all");
  const overflows = body.scrollHeight > body.clientHeight + 2;
  const atEnd = body.scrollTop + body.clientHeight >= body.scrollHeight - 2;
  more.hidden = !overflows || atEnd;
  if (all) {
    all.hidden = !overflows && !expanded;
    all.textContent = expanded ? "Свернуть" : "Показать все";
  }
  if (foot) foot.hidden = more.hidden && (!all || all.hidden);
}

function capInit(wrap) {
  const body = wrap.querySelector("[data-cap-body]");
  if (!body) return;
  capUpdate(wrap);
  body.addEventListener("scroll", () => capSync(wrap), { passive: true });
  wrap.querySelector("[data-cap-more]")?.addEventListener("click", () => {
    body.scrollBy({ top: body.clientHeight, behavior: "smooth" });
  });
  wrap.querySelector("[data-cap-all]")?.addEventListener("click", () => {
    const expanded = body.classList.toggle("is-all");
    if (expanded) {
      body.scrollTop = 0;
    } else {
      body.style.maxHeight = body.dataset.capH ? `${body.dataset.capH}px` : "";
    }
    capSync(wrap);
  });
}

function ensureCap(wrap) {
  const body = wrap.querySelector("[data-cap-body]");
  if (!body || !body.offsetParent) return;
  if (!wrap.dataset.capReady) {
    wrap.dataset.capReady = "1";
    capInit(wrap);
  } else {
    capUpdate(wrap);
  }
}

document.querySelectorAll("[data-cap]").forEach(ensureCap);
window.addEventListener("resize", () => {
  document.querySelectorAll("[data-cap]").forEach((wrap) => {
    const body = wrap.querySelector("[data-cap-body]");
    if (body && body.offsetParent) capUpdate(wrap);
  });
});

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
    if (!event.dataTransfer) return;
    const id = row.getAttribute("data-chat-id") || "";
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", id);
    event.dataTransfer.setData("text/chat-id", id);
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
    const transfer = event.dataTransfer;
    const id = transfer?.getData("text/chat-id") || transfer?.getData("text/plain");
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

document.addEventListener("keydown", (event) => {
  const dialog = document.querySelector(".overlay .dialog[role='dialog']");
  if (!dialog) return;
  if (event.key === "Escape") {
    const close = dialog.querySelector("a.icon-btn[href]");
    if (close) window.location.assign(close.href);
  }
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    dialog.querySelector("form")?.requestSubmit();
  }
});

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
