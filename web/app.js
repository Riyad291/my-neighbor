"use strict";
const $ = (selector) => document.querySelector(selector);
let config, current, busy = false, allPrograms = [], selectedCategory = "All";
const icons = {family: "basket", work: "wallet", energy: "sun"};
function node(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text !== undefined) item.textContent = text;
  return item;
}
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", "#i-" + name); svg.append(use); svg.setAttribute("aria-hidden", "true");
  return svg;
}
async function api(path, body) {
  const response = await fetch(path, {method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? {} : {"Content-Type": "application/json"},
    body: body === undefined ? undefined : JSON.stringify(body)});
  let data;
  try { data = await response.json(); } catch { throw new Error("The server couldn't respond. Please try again."); }
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Please check your message and try again.");
  return data;
}
function error(message) { $("#error").textContent = message; $("#error").hidden = !message; }
function setBusy(value) {
  busy = value; $("#send").disabled = value; $("#message").disabled = value;
  $("#new-chat").disabled = value; $("#thinking").hidden = !value;
  $("#send").firstChild.textContent = value ? "Finding support…" : "Find support";
  document.querySelectorAll(".scenario").forEach(item => item.disabled = value);
  $("#screen-button").disabled = value || !current || current.missing.length > 0;
}
function setView(view) {
  $("#conversation-view").hidden = view !== "chat"; $("#programs-view").hidden = view !== "programs";
  for (const name of ["chat", "programs"]) {
    const item = $("#nav-" + name); item.classList.toggle("active", view === name);
    if (view === name) item.setAttribute("aria-current", "page"); else item.removeAttribute("aria-current");
  }
}
function programCard(program) {
  const card = node("article", "program-card");
  const top = node("div", "program-top"), visual = node("span", "program-icon");
  visual.append(icon(program.icon)); top.append(visual, node("span", "program-status", "Worth exploring"));
  card.append(top, node("h3", "", program.name), node("span", "program-category", program.category),
    node("p", "program-description", program.description));
  const details = node("details"); details.append(node("summary", "", "Why this program?"),
    node("p", "program-basis", program.basis), node("p", "", program.next_step)); card.append(details);
  const links = node("div", "program-links");
  for (const [label, url] of [["Application guide", program.source_url + "#how-to-apply"], ["Official source", program.source_url]]) {
    const link = node("a", "", label); link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer"; links.append(link);
  }
  card.append(links, node("span", "program-review", "Source reviewed " + program.reviewed_on));
  return card;
}
function renderCatalog() {
  $("#catalog").replaceChildren(...allPrograms.filter(p => selectedCategory === "All" || p.category === selectedCategory).map(programCard));
  $("#filters").replaceChildren(...["All", ...new Set(allPrograms.map(p => p.category))].map(category => {
    const button = node("button", "filter" + (selectedCategory === category ? " active" : ""), category);
    button.setAttribute("aria-pressed", String(selectedCategory === category));
    button.onclick = () => { selectedCategory = category; renderCatalog(); }; return button;
  }));
}
function facts(answers) {
  const money = value => new Intl.NumberFormat("en-US", {style:"currency",currency:"USD",maximumFractionDigits:0}).format(value);
  const count = (name) => answers[name] === undefined ? null : String(answers[name]);
  let income = null;
  if (answers.n_adults !== undefined && answers.n_children !== undefined) {
    let total = 0, complete = true;
    for (const group of ["adults", "children"]) for (let i=0;i<answers["n_"+group];i++) {
      for (const field of ["employment_income", "self_employment_income", "social_security"]) {
        const value = answers[`${group}.${i}.${field}`];
        if (value === undefined) complete = false; else total += value;
      }
    }
    if (complete) income = money(total) + " / year";
  }
  const rows = [["Location", answers.state === "NY" ? "New York State" : null, "home"],
    ["Adults", count("n_adults"), "person"], ["Children", count("n_children"), "person"],
    ["Total income", income, "wallet"], ["Monthly rent", answers.rent === undefined ? null : money(answers.rent), "home"]];
  $("#household-facts").replaceChildren(...rows.map(([label,value,image]) => {
    const row = node("div"), dt=node("dt"), dd=node("dd", value === null ? "unknown" : "", value ?? "Not shared yet");
    dt.append(icon(image), document.createTextNode(label)); row.append(dt,dd); return row;
  }));
}
function render(snapshot) {
  current = snapshot;
  document.body.classList.toggle("messages-active", snapshot.messages.length > 0);
  $("#messages").replaceChildren(...snapshot.messages.map(message => {
    const row=node("div","message "+message.role), content=node("div","message-content");
    content.append(node("div","message-label",message.role === "user" ? "YOU" : "NEIGHBOR"), node("div","message-text",message.text));
    row.append(node("span","avatar","n·"),content); return row;
  }));
  facts(snapshot.answers);
  $("#matches-section").hidden = !snapshot.programs.length;
  $("#matches").replaceChildren(...snapshot.programs.map(programCard));
  $("#match-count").textContent = `${snapshot.programs.length} options`;
  $("#tool-trace").replaceChildren(...snapshot.trace.map(item => node("li", "", (item.ok ? "✓ " : "! ") + item.tool)));
  if (!snapshot.trace.length) $("#tool-trace").append(node("li","","No tools called yet."));
  $("#screen-button").disabled = busy || snapshot.missing.length > 0;
  $("#screen-hint").textContent = snapshot.missing.length ? "More household facts are needed." : "Facts recorded. Optional historical comparison.";
  const result = $("#screen-result"); result.hidden = !snapshot.screening; result.replaceChildren();
  if (snapshot.screening) {
    const screening=snapshot.screening;
    result.append(node("strong","",`Historical model · ${screening.year}`));
    result.append(node("p","","Model-positive programs (not current eligibility):"));
    const tags=node("div","screen-tags");
    for (const id of screening.likely_eligible || []) tags.append(node("span","screen-tag",id.replaceAll("_"," ").toUpperCase()));
    if (!tags.children.length) tags.append(node("span","","No positive matches in this run."));
    result.append(tags, node("p","","Other programs remain unconfirmed. Check current requirements with the agency."));
  }
}
async function send(text) {
  if (busy || !text.trim()) return;
  error(""); setView("chat"); setBusy(true);
  try { render(await api("/api/chat", {message:text})); $("#message").value=""; }
  catch (failure) { error(failure.message); }
  finally { setBusy(false); $("#message").focus(); }
}
async function reset() {
  if (busy) return false;
  error(""); setBusy(true);
  try { render(await api("/api/reset",{})); setView("chat"); return true; }
  catch(failure) { error(failure.message); return false; }
  finally { setBusy(false); }
}
$("#chat-form").addEventListener("submit", event => {event.preventDefault(); send($("#message").value);});
$("#message").addEventListener("keydown",event=>{if(event.key==="Enter" && !event.shiftKey && !event.isComposing){event.preventDefault();send(event.target.value);}});
$("#new-chat").onclick=reset;
$("#nav-chat").onclick=()=>setView("chat"); $("#nav-programs").onclick=()=>setView("programs");
$("#screen-button").onclick=()=>send("Run the historical screening.");
$("#about-button").onclick=()=>$("#about-dialog").showModal();
$("#mode-button").onclick=()=>$("#about-dialog").showModal();
$("#close-about").onclick=()=>$("#about-dialog").close();
async function initialize() {
  try {
    [config, current, {programs:allPrograms}] = await Promise.all([api("/api/config"),api("/api/session"),api("/api/programs")]);
    const live=config.mode==="live";
    $("#mode-button").textContent=live ? "Live Claude mode" : "Guided demo";
    $("#mode-button").classList.toggle("live",live);
    $("#mode-notice").textContent=live ? "Your conversation uses Claude. Start with fictional information while testing." : "Guided demo · Fictional examples and topic search. No live AI connection.";
    $("#scenarios").replaceChildren(...config.scenarios.map(scenario=>{
      const button=node("button","scenario");button.append(icon(icons[scenario.id]),node("strong","",scenario.title),node("span","",scenario.label));
      button.onclick=async()=>{if(await reset())await send(scenario.text);};return button;
    }));
    $("#limitations").replaceChildren(...config.limitations.map(item=>node("li","",item)));
    render(current);renderCatalog();
  } catch(failure) {error("Couldn't connect to the app. Refresh the page once the Python server is running.");$("#mode-button").textContent="Connection unavailable";$("#send").disabled=true;}
}
initialize();
