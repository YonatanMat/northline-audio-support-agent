const byId = id => document.getElementById(id);
const input = byId("question");
let busy = false;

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
    answer.append(details(doc.id + " · " + doc.title, node("p",doc.text)));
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
  byId("settings").disabled = state.server_live;
  renderOrders(state.orders);
  byId("turns").replaceChildren();
  state.turns.forEach(renderTurn);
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

async function perform(action) {
  if (busy) return;
  busy = true;
  byId("send").disabled = true;
  byId("status").textContent = "Working…";
  try {
    await action();
    byId("status").textContent = "";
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
document.querySelector("form").onsubmit = event => {
  event.preventDefault();
  const question = input.value.trim();
  if (!question) return;
  perform(async () => {
    await request("/api/chat",{question});
    if (input.value.trim() === question) input.value = "";
    await refresh();
  });
};
input.onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    document.querySelector("form").requestSubmit();
  }
};
const modeDialog = byId("mode-dialog");
byId("settings").onclick = () => modeDialog.showModal();
byId("dismiss").onclick = () => modeDialog.close();
modeDialog.onclose = () => { byId("api-key").value = ""; };
for (const mode of ["live","offline"]) {
  byId(mode).onclick = () => {
    const key = byId("api-key").value;
    modeDialog.close();
    perform(async () => {
      await request("/api/mode", {mode, key:mode === "live" ? key : ""});
      await refresh();
    });
  };
}
perform(refresh);
