"use strict";
// Neighbor: talk, read the reply. Tap the 8-bit neighbor to start listening and
// tap again to stop; the browser (Web Speech API) transcribes what you said and
// it is sent to POST /api/chat. The reply is shown as text while the neighbor
// mouths it (no sound). The microphone only runs between your two taps.
// States: idle -> listening -> thinking -> speaking -> idle
const $ = (selector) => document.querySelector(selector);
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const orb = $("#orb"), hint = $("#hint"), youLine = $("#you"), botLine = $("#neighbor");

const MAX_LISTEN_MS = 60000;  // safety stop if nobody taps
const HINTS = {
  idle: "Tap me and tell me what’s going on.",
  listening: "Listening… tap me when you’re done.",
  thinking: "Finding a clearer next step…",
  speaking: "Tap me to skip ahead and answer.",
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
    thinking: "Thinking", speaking: "Answering. Tap to skip and talk"}[next]);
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

function link(text, href, external) {
  const a = node("a", "program-link", text);
  a.href = href;
  if (external) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
  return a;
}

// A library, a place with free computers, or a public restroom.
function nearbyCard(place) {
  const card = node("article", "program-card place-card");
  const top = node("div", "program-top");
  top.append(node("span", "program-category", `${place.distance_miles} mi away`),
             node("span", "program-cost place-status", place.today));
  card.append(top, node("h3", "", place.name));
  const where = [place.address, place.kind].filter(Boolean).join(" · ");
  if (where) card.append(node("p", "", where));
  if (place.details.length) card.append(node("p", "place-note", place.details.join(" · ")));
  const links = node("div", "place-links");
  if (place.phone) links.append(link(`Call ${place.phone}`, "tel:" + place.phone.replace(/[^\d+]/g, "")));
  if (place.website) links.append(link("Website", place.website, true));
  links.append(link("Directions", place.directions_url, true));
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
  const nearby = snapshot.nearby;
  $("#nearby").hidden = !(nearby && nearby.places.length);
  $("#nearby-title").textContent = nearby ? `${nearby.title} near you` : "";
  $("#nearby-meta").textContent = nearby ? `Near ${nearby.near} · checked ${nearby.checked_at}` : "";
  $("#nearby-places").replaceChildren(...(nearby ? nearby.places.map(nearbyCard) : []));
  if (nearby) $("#nearby-source").href = nearby.source;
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
  finishSpeaking();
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
      "no-speech": "I didn’t hear anything. Tap me when you’re ready.",
      "audio-capture": "No microphone was found.",
      "network": "The browser’s speech service couldn’t be reached. Check your connection and tap again.",
      "aborted": "",
    }[event.error] ?? "Listening stopped unexpectedly. Tap me to try again.";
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
    speak(botLine.textContent);
  } catch (problem) {
    if (mine === generation) setState("idle", problem.message);
  }
}

// ---------- speaking (text appears while the neighbor mouths it; no sound) ----------
let speech = null;   // {words, shown, timer}
function speak(text) {
  finishSpeaking();
  const words = text.split(/(\s+)/);
  if (!text.trim() || reducedMotion) { botLine.textContent = text; speakBriefly(); return; }
  const count = words.filter(w => w.trim()).length;
  const step = Math.max(45, Math.min(140, 9000 / count));        // long replies go faster
  speech = {words, shown: 0, timer: null};
  botLine.textContent = "";
  setState("speaking");
  const tick = () => {
    if (!speech) return;
    while (speech.shown < speech.words.length && !speech.words[speech.shown].trim()) speech.shown++;
    speech.shown++;
    botLine.textContent = speech.words.slice(0, speech.shown).join("");
    if (speech.shown >= speech.words.length) { speech = null; setState("idle", "Tap me to answer."); return; }
    speech.timer = setTimeout(tick, step);
  };
  tick();
}
function speakBriefly() {   // reduced motion: show the text at once, mouth moves for a moment
  setState("speaking");
  speech = {words: [], shown: 0, timer: setTimeout(() => { speech = null; setState("idle", "Tap me to answer."); }, 1500)};
}
function finishSpeaking() {
  if (!speech) return;
  clearTimeout(speech.timer);
  if (speech.words.length) botLine.textContent = speech.words.join("");
  speech = null;
  if (state === "speaking") setState("idle", "Tap me to answer.");
}

// ---------- the neighbor ----------
orb.addEventListener("click", () => {
  if (state === "speaking") { finishSpeaking(); startListening(); }
  else if (state === "idle") startListening();
  else if (state === "listening") stopListening(Boolean(heard));  // stop the mic; send if anything was heard
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || $("#about-dialog").open) return;
  if (state === "listening") stopListening(false);
  if (state === "speaking") finishSpeaking();
});

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const sprite = $("#sprite");
const Sprite = window.NeighborSprite;
function loadLook() {
  try { const saved = JSON.parse(sessionStorage.getItem("neighbor-look")); if (saved && saved.style) return saved; } catch {}
  return newLook();
}
function newLook(previous) {
  const look = Sprite.randomLook(previous);
  try { sessionStorage.setItem("neighbor-look", JSON.stringify(look)); } catch {}
  return look;
}
let look = loadLook();
let gaze = 0, nextBlink = 0, blinkUntil = 0, mouth = 0, nextMouth = 0, lastFace = "";
document.addEventListener("pointermove", (event) => {    // idle: the neighbor watches you
  const box = sprite.getBoundingClientRect();
  const dx = event.clientX - (box.left + box.width / 2);
  gaze = Math.abs(dx) < box.width * 0.6 ? 0 : Math.sign(dx);
});

function animate(time) {
  if (state === "listening" && mic) {
    mic.analyser.getByteTimeDomainData(mic.data);
    let sum = 0;
    for (const value of mic.data) sum += ((value - 128) / 128) ** 2;
    level += (Math.min(1, Math.sqrt(sum / mic.data.length) * 7) - level) * 0.2;
  } else level *= 0.9;

  if (time > nextBlink) { blinkUntil = time + 140; nextBlink = time + 2500 + Math.random() * 3500; }
  if (time > nextMouth) { mouth = state === "speaking" ? [0, 1, 2, 1, 2][Math.floor(Math.random() * 5)] : 0;
                          nextMouth = time + (reducedMotion ? 260 : 110); }
  const beat = Math.floor(time / 420);
  const face = {
    mood: state,
    blink: state !== "speaking" && time < blinkUntil,
    look: state === "idle" ? gaze : state === "thinking" ? 1 : 0,
    mouth,
    waves: state === "listening" ? (mic ? Math.min(3, Math.round(level * 4)) || 1 : 1 + beat % 3) : 0,
    dots: state === "thinking" ? 1 + beat % 3 : 0,
  };
  const key = JSON.stringify(face);
  if (key !== lastFace) { Sprite.draw(sprite, look, face); lastFace = key; }
  orb.style.setProperty("--level", level.toFixed(3));
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);

function meetNewNeighbor() {
  look = newLook(look);
  lastFace = "";                       // force a redraw
  if (window.NeighborCity) window.NeighborCity.newScene();
  orb.classList.remove("swap"); void orb.offsetWidth; orb.classList.add("swap");
}

// ---------- page controls ----------
async function reset() {
  generation++;
  stopListening(false);
  finishSpeaking();
  meetNewNeighbor();
  try { render(await api("/api/reset", {})); setState("idle"); }
  catch (problem) { setState("idle", problem.message); }
}
$("#new-chat").onclick = reset;
$("#about-button").onclick = () => $("#about-dialog").showModal();
$("#close-about").onclick = () => $("#about-dialog").close();
window.addEventListener("pagehide", () => stopListening(false));

async function initialize() {
  if (window.NeighborCity) window.NeighborCity.start($("#city"));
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
