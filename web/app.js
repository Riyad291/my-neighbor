"use strict";
// Neighbor: talk, read the reply. Tap the bubble to start listening and tap it
// again to stop; the browser (Web Speech API) transcribes what you said and it
// is sent to POST /api/chat. The reply is shown as text. The microphone only
// runs between your two taps; it never reopens on its own.
// States: idle -> listening -> thinking -> idle
const $ = (selector) => document.querySelector(selector);
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const orb = $("#orb"), hint = $("#hint"), youLine = $("#you"), botLine = $("#neighbor");

const MAX_LISTEN_MS = 60000;  // safety stop if nobody taps
const HINTS = {
  idle: "Tap the bubble and tell me what’s going on.",
  listening: "Listening… tap the bubble when you’re done.",
  thinking: "Finding a clearer next step…",
};

let state = "idle", supported = false;
let recognizer = null, heard = "", cancelled = false, failure = "";
let maxTimer = null;
let mic = null;               // {stream, context, analyser, data} for the bubble's reaction to your voice
let generation = 0;           // bumps on reset so stale replies are ignored
let level = 0;

function node(tag, className, text) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (text !== undefined) item.textContent = text;
  return item;
}

function setState(next, message) {
  state = next;
  document.body.dataset.state = next;
  hint.textContent = message || HINTS[next];
  orb.setAttribute("aria-label", {idle: "Tap to talk", listening: "Listening. Tap to stop and send",
    thinking: "Thinking"}[next]);
}

async function api(path, body) {
  const response = await fetch(path, {method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? {} : {"Content-Type": "application/json"},
    body: body === undefined ? undefined : JSON.stringify(body)});
  let data;
  try { data = await response.json(); } catch { throw new Error("The server couldn’t respond. Please try again."); }
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
  return data;
}

// ---------- rendering ----------
function programCard(program) {
  const card = node("article", "program-card");
  const top = node("div", "program-top");
  top.append(node("span", "program-category", program.category), node("span", "program-cost", program.cost));
  const tags = node("div", "program-tags");
  const today = program.speed === "today";
  tags.append(node("span", "program-speed" + (today ? " today" : ""), today ? "Same-day help" : "Apply, then wait"));
  if (program.provider === "Nonprofit") tags.append(node("span", "program-speed", "Nonprofit"));
  card.append(top, tags, node("h3", "", program.name), node("p", "", program.description));
  const who = node("div", "program-who");
  who.append(node("strong", "", "Who it’s for"), node("p", "", program.who));
  const how = node("div", "program-who");
  how.append(node("strong", "", "How to get it"), node("p", "", program.how));
  const link = node("a", "program-link", "Official page");
  link.href = program.source_url; link.target = "_blank"; link.rel = "noopener noreferrer";
  card.append(who, how, link);
  return card;
}

function placeCard(place) {
  const card = node("article", "program-card place-card");
  const top = node("div", "program-top");
  const open = place.today.startsWith("Open now") ? " open" : place.today.startsWith("Opens today") ? " soon" : "";
  top.append(node("span", "program-category", `${place.distance_miles} mi away`),
             node("span", "program-cost place-status" + open, place.today));
  const where = place.address + (place.location_info ? ` · ${place.location_info}` : "");
  card.append(top, node("h3", "", place.name), node("p", "", where));
  for (const service of place.services) {
    const block = node("div", "program-who");
    block.append(node("strong", "", service.kind), node("p", "", service.hours));
    if (service.notes) block.append(node("p", "place-note", service.notes));
    card.append(block);
  }
  const links = node("div", "place-links");
  if (place.phone) {
    const call = node("a", "program-link", `Call ${place.phone}`);
    call.href = "tel:" + place.phone.replace(/[^\d+]/g, "");
    links.append(call);
  }
  const directions = node("a", "program-link", "Directions");
  directions.href = place.directions_url; directions.target = "_blank"; directions.rel = "noopener noreferrer";
  links.append(directions);
  card.append(links);
  return card;
}

function render(snapshot) {
  const messages = snapshot.messages;
  const lastUser = [...messages].reverse().find(m => m.role === "user");
  const lastBot = [...messages].reverse().find(m => m.role !== "user");
  youLine.textContent = lastUser ? lastUser.text : "";
  botLine.textContent = lastBot ? lastBot.text : "";
  $("#captions").hidden = !messages.length;
  const food = snapshot.food;
  $("#food").hidden = !(food && food.places.length);
  $("#food-meta").textContent = food ? `Near ${food.near} · checked ${food.checked_at}` : "";
  $("#food-places").replaceChildren(...(food ? food.places.map(placeCard) : []));
  $("#programs").hidden = !snapshot.programs.length;
  $("#matches").replaceChildren(...snapshot.programs.map(programCard));
}

// ---------- listening ----------
async function openMic() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    if (state !== "listening") { stream.getTracks().forEach(t => t.stop()); return; }
    const context = new AudioContext(), analyser = context.createAnalyser();
    analyser.fftSize = 512;
    context.createMediaStreamSource(stream).connect(analyser);
    mic = {stream, context, analyser, data: new Uint8Array(analyser.fftSize)};
  } catch { /* the bubble just won't react to volume; recognition still works */ }
}

function closeMic() {
  if (!mic) return;
  mic.stream.getTracks().forEach(t => t.stop());
  mic.context.close();
  mic = null;
}

function startListening() {
  if (!supported || state === "listening" || state === "thinking") return;
  heard = ""; cancelled = false; failure = "";
  recognizer = new Recognition();
  recognizer.lang = "en-US";
  recognizer.continuous = true;      // keep listening until you tap again
  recognizer.interimResults = true;  // show words as they're recognised

  recognizer.onresult = (event) => {
    let text = "";
    for (let i = 0; i < event.results.length; i++) text += event.results[i][0].transcript;
    heard = text.replace(/\s+/g, " ").trim();
    youLine.textContent = heard;
    $("#captions").hidden = false;
  };
  recognizer.onerror = (event) => {
    cancelled = true;
    failure = {
      "not-allowed": "Microphone access is blocked. Allow it in your browser’s site settings, then tap again.",
      "service-not-allowed": "This browser’s speech service isn’t available.",
      "no-speech": "I didn’t hear anything. Tap the bubble when you’re ready.",
      "audio-capture": "No microphone was found.",
      "network": "The browser’s speech service couldn’t be reached. Check your connection and tap again.",
      "aborted": "",
    }[event.error] ?? "Listening stopped unexpectedly. Tap the bubble to try again.";
  };
  recognizer.onend = () => {
    clearTimeout(maxTimer);
    recognizer = null; closeMic();
    if (cancelled || !heard) { setState("idle", failure || undefined); return; }
    send(heard);
  };

  try { recognizer.start(); }
  catch { recognizer = null; setState("idle", "Couldn’t start the microphone. Tap to try again."); return; }
  setState("listening");
  maxTimer = setTimeout(() => recognizer && recognizer.stop(), MAX_LISTEN_MS);
  openMic();
}

function stopListening(keep) {
  if (!recognizer) return;
  if (!keep) cancelled = true;
  recognizer.stop();
}

// ---------- talking to the agent ----------
async function send(text) {
  const mine = generation;
  setState("thinking");
  youLine.textContent = text;
  try {
    const snapshot = await api("/api/chat", {message: text});
    if (mine !== generation) return;
    render(snapshot);
    setState("idle", "Tap the bubble to answer.");
  } catch (problem) {
    if (mine === generation) setState("idle", problem.message);
  }
}

// ---------- the bubble ----------
orb.addEventListener("click", () => {
  if (state === "idle") startListening();
  else if (state === "listening") stopListening(Boolean(heard));  // stop the mic; send if anything was heard
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || $("#about-dialog").open) return;
  if (state === "listening") stopListening(false);
});

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
function animate(time) {
  const t = time / 1000;
  let target = 0.04 + 0.03 * Math.sin(t * 1.3);                   // idle: slow breathing
  if (state === "listening" && mic) {
    mic.analyser.getByteTimeDomainData(mic.data);
    let sum = 0;
    for (const value of mic.data) sum += ((value - 128) / 128) ** 2;
    target = Math.min(1, Math.sqrt(sum / mic.data.length) * 7);
  } else if (state === "listening") target = 0.12 + 0.05 * Math.sin(t * 4);
  else if (state === "thinking") target = 0.1 + 0.06 * Math.sin(t * 6);
  if (reducedMotion) target = Math.min(target, 0.15);
  level += (target - level) * 0.2;
  orb.style.setProperty("--level", level.toFixed(3));
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);

// ---------- page controls ----------
async function reset() {
  generation++;
  stopListening(false);
  try { render(await api("/api/reset", {})); setState("idle"); }
  catch (problem) { setState("idle", problem.message); }
}
$("#new-chat").onclick = reset;
$("#about-button").onclick = () => $("#about-dialog").showModal();
$("#close-about").onclick = () => $("#about-dialog").close();
window.addEventListener("pagehide", () => stopListening(false));

async function initialize() {
  try {
    const [config, snapshot] = await Promise.all([api("/api/config"), api("/api/session")]);
    const live = config.mode === "live";
    $("#mode-note").textContent = live
      ? "Right now Neighbor is powered by Claude, an AI model from Anthropic, so your messages are also sent to Anthropic."
      : "Right now Neighbor uses its built-in guided mode: it runs entirely on this server and understands common requests. Messages are not sent to any AI company.";
    $("#limitations").replaceChildren(...config.limitations.map(item => node("li", "", item)));
    render(snapshot);
    supported = Boolean(Recognition);
    if (!supported) { setState("idle", "Talking to Neighbor needs Chrome, Edge or Safari. This browser doesn’t support speech recognition."); return; }
    orb.disabled = false;
    setState("idle");
  } catch {
    setState("idle", "Couldn’t connect. Refresh the page once the Python server is running.");
    $("#mode-note").textContent = "Neighbor couldn’t reach its server.";
  }
}
initialize();
