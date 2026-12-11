"use strict";
const $ = id => document.getElementById(id);
const el = (tag, props = {}, children = []) => {
  const node = Object.assign(document.createElement(tag), props);
  children.forEach(child => { if (child != null) node.append(child); });
  return node;
};
let state, page = 0, busy = false, current = null;
async function request(url, payload) {
  const response = await fetch(url, payload === undefined ? {cache: "no-store"} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || "無法存檔");
  return body;
}
function status(message) { $("status").textContent = message; }
function setBusy(value) {
  busy = value;
  document.querySelectorAll("button,textarea").forEach(node => { node.disabled = value || (!!state.closed_at && !!node.closest("main")); });
  $("prev").disabled = value || page === 0;
  $("next").disabled = value || page === state.meeting.items.length + 1;
}
async function save() {
  if (!current || state.closed_at) return true;
  const {item, note, choice} = current;
  const old = state.answers[item.id];
  if (!choice) {
    if (note.value.trim()) { status("先點一個選項，再存補充。"); return false; }
    return true;
  }
  if (old && old.choice === choice && old.note === note.value) return true;
  state = await request("/api/answer", {item: item.id, choice, note: note.value});
  status("已存檔");
  return true;
}
async function go(destination) {
  if (busy) return;
  setBusy(true);
  try { if (await save()) { page = destination; render(); } }
  catch (error) { status("沒存到，請重試：" + error.message); }
  finally { setBusy(false); }
}
function overview(box) {
  box.append(el("h1", {textContent: state.meeting.title}));
  box.append(el("p", {className: "meta", textContent: `第 ${state.meeting.no} 場，共 ${state.meeting.items.length} 題`}));
  state.meeting.open?.forEach(text => box.append(el("p", {textContent: text})));
  const list = el("ol", {className: "agenda"});
  state.meeting.items.forEach((item, index) => {
    const button = el("button", {type: "button", className: "ghost", textContent: `${index + 1}．${item.title}`});
    button.onclick = () => go(index + 1);
    list.append(el("li", {}, [button]));
  });
  box.append(list);
}
function topic(box, item) {
  box.append(el("h1", {textContent: item.title}));
  box.append(el("p", {className: "meta", textContent: item.task}));
  if (item.situation) box.append(el("p", {textContent: item.situation}));
  if (item.body) box.append(el("ul", {className: "points"}, item.body.split("｜").map(text => el("li", {textContent: text}))));
  if (item.detail) box.append(el("details", {}, [el("summary", {textContent: "詳細脈絡"}), el("p", {textContent: item.detail})]));
  const answer = state.answers[item.id];
  const note = el("textarea", {maxLength: 1000, placeholder: "要補充的話", value: answer?.note || "", disabled: !!state.closed_at});
  note.setAttribute("aria-label", "補充");
  current = {item, note, choice: answer?.choice || null};
  const options = el("div", {className: "opts"});
  item.options.forEach(([choice, label]) => {
    const button = el("button", {type: "button", textContent: label, disabled: !!state.closed_at});
    button.setAttribute("aria-pressed", String(current.choice === choice));
    button.onclick = () => {
      current.choice = choice;
      options.querySelectorAll("button").forEach(node => node.setAttribute("aria-pressed", String(node === button)));
      status("已選，按下一頁時存檔。");
    };
    options.append(button);
  });
  box.append(options, note);
  const button = el("button", {type: "button", className: "ghost", textContent: "儲存答案", disabled: !!state.closed_at});
  button.onclick = () => go(page);
  box.append(button);
}
function summary(box) {
  const items = state.meeting.items;
  const done = items.filter(item => state.answers[item.id]);
  box.append(el("h1", {textContent: `這場已回 ${done.length} 題，${items.length - done.length} 題未答`}));
  items.forEach(item => {
    const answer = state.answers[item.id];
    const label = item.options.find(option => option[0] === answer?.choice)?.[1] || "未答，留待下一場";
    box.append(el("div", {className: "decision"}, [el("span", {textContent: item.title}),
      el("span", {className: "a", textContent: label}), el("span", {className: "note", textContent: answer?.note || ""})]));
  });
  state.meeting.close?.forEach(text => box.append(el("p", {textContent: text})));
  const close = el("button", {className: "cta", type: "button", textContent: state.closed_at ? "已散會，記錄已凍結" : "散會，凍結會議記錄", disabled: !!state.closed_at});
  close.onclick = async () => {
    if (busy || state.closed_at) return;
    setBusy(true);
    try { state = await request("/api/close", {}); render(); }
    catch (error) { status("散會沒存到，請重試：" + error.message); }
    finally { setBusy(false); }
  };
  box.append(close);
  if (state.closed_at) box.append(el("p", {textContent: "會議記錄已存至資料夾內的 meeting-state.json。"}),
    el("a", {href: "/api/state", download: "meeting-minutes.json", textContent: "下載會議記錄"}));
}
function render() {
  current = null;
  document.title = `Mekiki｜${state.meeting.title}`;
  const box = $("slide"); box.replaceChildren();
  if (page === 0) overview(box);
  else if (page <= state.meeting.items.length) topic(box, state.meeting.items[page - 1]);
  else summary(box);
  box.append(el("p", {id: "status", className: "st", role: "status", textContent: current && state.answers[current.item.id] ? "已存檔" : ""}));
  $("count").textContent = `${page + 1} / ${state.meeting.items.length + 2}`;
  $("dots").replaceChildren(...Array.from({length: state.meeting.items.length + 2}, (_, index) => el("i", {className: index === page ? "on" : ""})));
  setBusy(false);
  if (state.closed_at) box.querySelectorAll("button,textarea").forEach(node => { node.disabled = true; });
  scrollTo(0, 0);
}
$("prev").onclick = () => go(page - 1);
$("next").onclick = () => go(page + 1);
addEventListener("beforeunload", event => {
  if (!current || state.closed_at) return;
  const old = state.answers[current.item.id];
  if (current.choice !== (old?.choice || null) || current.note.value !== (old?.note || "")) {
    event.preventDefault(); event.returnValue = "";
  }
});
request("/api/state").then(data => { state = data; render(); }).catch(() => {
  $("slide").textContent = "讀不到會議，請確認服務仍在執行後重新整理。";
  $("prev").disabled = $("next").disabled = true;
});
