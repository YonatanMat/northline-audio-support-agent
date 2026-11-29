const byId = id => document.getElementById(id);
const input = byId("question");
let busy = false;
let liveProviders = [];

function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

async function request(path, data) {
  const options = data ? {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)} : {};
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || "Request failed.");
  return body;
}

function details(title, content) {
  const panel = node("details", undefined, "details");
  panel.append(node("summary", title), content);
  return panel;
}

function renderTurn(turn) {
  const user = node("div", undefined, "message user");
  user.append(node("b", "You"), document.createTextNode(turn.question));
  const answer = node("div", undefined, "message assistant");
  answer.append(node("b","Northline Support"), document.createTextNode(turn.answer));
  for (const doc of turn.sources) {
    const passage = node("p",doc.text);
    if (doc.url && doc.url.startsWith("https://")) {
      const link = node("a","Manufacturer specifications");
      link.href = doc.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      passage.append(" ",link);
    }
    answer.append(details(doc.id + " · " + doc.title, passage));
  }
  if (turn.trace.length) {
    const log = node("ol");
    for (const step of turn.trace) {
      const item = node("li",step.tool);
      item.append(node("pre", JSON.stringify({input:step.arguments, result:step.result},null,2)));
      log.append(item);
    }
    answer.append(details("Tools used (" + turn.trace.length + ")",log));
  }
  byId("turns").append(user,answer);
}

async function refresh() {
  const state = await request("/api/state");
  byId("mode").textContent = state.mode;
  byId("claude-tier").value = state.active_model === "claude-sonnet-5-5" ? "sonnet" : "default";
  liveProviders = state.live_providers || [];
  byId("settings").disabled = state.server_live;
  renderOrders(state.orders);
  byId("turns").replaceChildren();
  state.turns.forEach(renderTurn);
  const latest = state.turns.at(-1);
  const panel = byId("resolution-summary");
  panel.replaceChildren();
  const issue = latest?.resolution;
  if (issue) {
    const facts = node("dl");
    for (const [label,value] of Object.entries({
      Product:issue.product, Order:issue.order_id, Symptom:issue.symptom,
      "Checks tried":issue.checks.join("; "), Preference:issue.outcome,
      "Still needed":issue.missing.join(", "), Ticket:issue.ticket
    })) {
      if (value) facts.append(node("dt",label),node("dd",value));
    }
    const end = node("button","End this issue");
    end.onclick = () => submitQuestion("End this issue");
    const summary = details("Current issue summary",facts);
    summary.append(end);
    panel.append(summary);
  }
  byId("resolution-start").textContent = issue ? "Resume issue" : "Resolve an issue";
  byId("resolution-start").onclick = () => submitQuestion(issue ? "Resume my issue" : "Help resolve a product issue");
  byId("choices").replaceChildren();
  for (const choice of latest?.choices || []) {
    const button = node("button",choice);
    button.onclick = () => submitQuestion(choice);
    byId("choices").append(button);
  }
  renderCases(state.tickets);
  byId("refunds").replaceChildren();
  for (const refund of state.refunds) {
    const box = node("div","Refund request · " + refund.order_id + " · " + refund.status,"refund");
    if (refund.status === "pending") {
      const button = node("button","Approve simulated submission","approve");
      button.onclick = () => perform(async () => {
        await request("/api/approve",{order_id:refund.order_id});
        await refresh();
      });
      box.append(button);
    }
    byId("refunds").append(box);
  }
  const scroll = byId("scroll");
  scroll.scrollTop = scroll.scrollHeight;
}

async function perform(action, pending = "Working…") {
  if (busy) return;
  busy = true;
  byId("send").disabled = true;
  byId("status").textContent = pending;
  try {
    byId("status").textContent = (await action()) || "";
  } catch (err) {
    byId("status").textContent = err.message;
  } finally {
    busy = false;
    byId("send").disabled = false;
  }
}

function renderOrders(orders) {
  byId("orders").replaceChildren();
  for (const {id, product} of orders) {
    const item = node("button",undefined,"order");
    item.append(node("strong",product),node("small",id));
    item.onclick = () => {
      input.value = "What is the status of " + id + "?";
      input.focus();
    };
    byId("orders").append(item);
  }
}
document.querySelectorAll("[data-prompt]").forEach(button => button.onclick = () => {
  input.value = button.dataset.prompt;
  input.focus();
});
function submitQuestion(question) {
  if (!question) return;
  perform(async () => {
    await request("/api/chat",{question});
    if (input.value.trim() === question) input.value = "";
    await refresh();
  }, byId("mode").textContent === "Offline demo" ? "Working…" : "Waiting for a reply from " + byId("mode").textContent + "…");
}
document.querySelector("form").onsubmit = event => {
  event.preventDefault();
  submitQuestion(input.value.trim());
};
byId("guide-start").onclick = () => submitQuestion("Start guided troubleshooting");

let articles = [];
function renderArticles() {
  const terms = byId("library-search").value.toLowerCase().trim().split(/\s+/);
  const list = byId("articles");
  list.replaceChildren();
  for (const article of articles) {
    const text = [article.id,article.title,article.text].join(" ").toLowerCase();
    if (terms.every(term => text.includes(term))) {
      list.append(details(article.title + " · " + article.id,node("p",article.text)));
    }
  }
  if (!list.childElementCount) list.append(node("p","No matching topics. Try a shorter search."));
}
byId("browse").onclick = () => perform(async () => {
  articles = await request("/api/handbook");
  renderArticles();
  byId("library").showModal();
});
byId("library-search").oninput = renderArticles;
byId("cases-open").onclick = () => {
  byId("case-error").textContent = "";
  byId("cases").showModal();
};
document.querySelectorAll("[data-close]").forEach(button => {
  button.onclick = () => byId(button.dataset.close).close();
});

function renderCases(cases) {
  const list = byId("case-list");
  list.replaceChildren();
  if (!cases.length) list.append(node("p","No cases yet. Ask support to open a ticket or finish a troubleshooting guide."));
  for (const item of cases) {
    const box = node("section",undefined,"case");
    box.append(node("strong",item.id + " · " + item.status),node("p",item.summary));
    for (const event of item.events) {
      box.append(node("p",event.created + " UTC · " + event.kind + (event.note ? " · " + event.note : ""),"event"));
    }
    const note = node("input");
    note.maxLength = 800;
    note.placeholder = "Add details or a check you tried";
    note.setAttribute("aria-label","Note for " + item.id);
    const actions = node("div",undefined,"desk-actions");
    function action(label,kind) {
      const button = node("button",label);
      button.onclick = () => perform(async () => {
        try {
          byId("case-error").textContent = "";
          await request("/api/ticket",{ticket_id:item.id,action:kind,note:note.value});
          await refresh();
        } catch (error) {
          byId("case-error").textContent = error.message;
        }
      });
      actions.append(button);
    }
    if (item.status === "Open") {
      box.append(note);
      action("Save note","note");
      action("Mark resolved","resolve");
    } else {
      action("Reopen case","reopen");
    }
    box.append(actions);
    list.append(box);
  }
}
input.onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    document.querySelector("form").requestSubmit();
  }
};
const modeDialog = byId("mode-dialog");
byId("settings").onclick = () => {
  if (busy) return;
  byId("mode-status").textContent = "";
  modeDialog.showModal();
  byId("api-key").focus();
};
byId("dismiss").onclick = () => modeDialog.close();
modeDialog.onclose = () => { byId("api-key").value = ""; };
modeDialog.oncancel = event => { if (busy) event.preventDefault(); };
byId("api-key").onkeydown = event => {
  if (event.key === "Enter" && !event.isComposing) {
    event.preventDefault();
    byId("live").click();
  }
};
for (const mode of ["live","offline"]) {
  byId(mode).onclick = () => {
    const key = byId("api-key").value;
    perform(async () => {
      const controls = ["live","offline","dismiss","api-key","claude-tier"].map(byId);
      controls.forEach(el => { el.disabled = true; });
      byId("mode-status").textContent = mode === "live" ? "Checking live model access…" : "Switching to offline chat…";
      try {
        if (mode === "live" && !liveProviders.includes("Anthropic")) throw new Error("Restart the Northline server console and reopen the shortcut to enable the updated live chat.");
        const result = await request("/api/mode", {mode, key:mode === "live" ? key : "",claude_tier:byId("claude-tier").value});
        if (mode === "live" && !result.verified_model) throw new Error("The older server is still running. Close its console and reopen the desktop shortcut.");
        await refresh();
        modeDialog.close();
        input.focus();
        return mode === "live" ? "Connected to " + result.verified_model + ". Send a message to start chatting." : "Offline chat is ready.";
      } catch (err) {
        byId("mode-status").textContent = err.message;
      } finally {
        controls.forEach(el => { el.disabled = false; });
      }
    });
  };
}
perform(refresh);
