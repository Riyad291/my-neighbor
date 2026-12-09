"use strict";
// The 8-bit New York street behind the page. Drawn at a tiny resolution
// (120 pixels tall) and scaled up, so every pixel stays chunky.
//
// A scene is a kind of block (brownstones, tenements with fire escapes,
// Midtown towers, or an elevated train line) at a time of day (day, sunset,
// night). Each new conversation picks a different scene. Taxis, cars, buses,
// people (some walking dogs) and sometimes a train go by.
//
// window.NeighborCity = {start(canvas), newScene()}
(() => {
  const H = 120, GROUND = 96, FPS = 12;
  const BLOCKS = ["brownstones", "tenements", "midtown", "elevated"];
  const TIMES = ["day", "sunset", "night"];
  const SKY = {
    day: {bands: ["#6fbfe8", "#86cbee", "#9fd7f2", "#b9e3f6", "#d2eef9"], far: "#9ab6cc", lit: 0.04, glass: "#a9d4ee"},
    sunset: {bands: ["#2e2550", "#55306a", "#8a3f6b", "#c4536a", "#e9775a", "#f6a65a"], far: "#4f3a5c", lit: 0.35, glass: "#f0a77a"},
    night: {bands: ["#060a1c", "#0a1028", "#0e1834", "#132042", "#18284e"], far: "#1b2846", lit: 0.55, glass: "#27375c"},
  };
  const SKIN = ["#ffdcc2", "#f3c39b", "#e2ab7f", "#c68652", "#8f5a33", "#5d3a22"];
  const HAIR = ["#15110e", "#3a2418", "#6b4226", "#d9b45e", "#b9b9b9", "#15110e"];
  const SHIRT = ["#e4572e", "#3f88c5", "#f2a541", "#7d5ba6", "#2e9e6e", "#d94f8a", "#e8e8e8", "#4c5b8a"];
  const CAR = ["#c0392b", "#2c3e50", "#ecf0f1", "#7f8c8d", "#2980b9", "#16a085", "#8e44ad"];

  let canvas, ctx, base, scene, W = 200, things = [], last = 0, acc = 0, nextCar = 0, nextPerson = 0, nextTrain = 0;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function rng(seed) {   // small seeded random so a scene always draws the same way
    return () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  }
  const pick = (r, list) => list[Math.floor(r() * list.length)];
  const between = (r, a, b) => a + Math.floor(r() * (b - a + 1));

  // ---------- the still part of the scene ----------
  function paintStill() {
    base = document.createElement("canvas");
    base.width = W; base.height = H;
    const g = base.getContext("2d");
    const R = (x, y, w, h, c) => { g.fillStyle = c; g.fillRect(Math.round(x), Math.round(y), w, h); };
    const r = rng(scene.seed);
    const sky = SKY[scene.time];
    const night = scene.time === "night";
    const lit = () => r() < sky.lit;

    // sky in flat bands, with a dithered edge between them
    const bandH = Math.ceil(GROUND / sky.bands.length);
    sky.bands.forEach((c, i) => {
      R(0, i * bandH, W, bandH, c);
      if (i) for (let x = (i % 2); x < W; x += 2) R(x, i * bandH - 1, 1, 1, c);
    });
    if (night) {
      for (let i = 0; i < W / 4; i++) R(between(r, 0, W - 1), between(r, 0, 50), 1, 1, r() < 0.3 ? "#fff6c8" : "#9aa6d6");
      const mx = Math.round(W * 0.14);
      R(mx, 8, 6, 8, "#f4f1d0"); R(mx - 1, 9, 1, 6, "#f4f1d0"); R(mx + 6, 9, 1, 6, "#f4f1d0"); R(mx + 2, 8, 5, 6, sky.bands[0]);
    } else if (scene.time === "day") {
      const sx = Math.round(W * 0.82);
      R(sx, 9, 8, 8, "#fff3a6"); R(sx - 1, 10, 10, 6, "#fff3a6"); R(sx + 1, 8, 6, 10, "#fff3a6");
    } else {
      const sx = Math.round(W * 0.7);
      for (let y = 0; y < 9; y++) { const half = Math.round(Math.sqrt(81 - (9 - y) ** 2)); R(sx - half, 60 + y, half * 2, 1, "#ffd27a"); }
    }

    // far skyline (always there: it's New York)
    const tall = scene.block === "midtown";
    for (let x = -4; x < W;) {
      const w = between(r, 5, 13), h = between(r, tall ? 34 : 22, tall ? 74 : 54);
      R(x, GROUND - h, w, h, sky.far);
      if (r() < 0.25) R(x + Math.floor(w / 2), GROUND - h - 4, 1, 4, sky.far);
      if (night) for (let y = GROUND - h + 3; y < GROUND - 4; y += 4) for (let wx = x + 1; wx < x + w - 1; wx += 3)
        if (r() < 0.25) R(wx, y, 1, 1, "#e9c86a");
      x += w + between(r, 0, 2);
    }

    // near buildings, by kind of block
    const window_ = (x, y, w, h) => R(x, y, w, h, lit() ? "#ffd56b" : night ? "#1d2235" : sky.glass);
    const brownstone = (x) => {
      const w = between(r, 16, 21), h = between(r, 30, 40), c = pick(r, ["#7a4a35", "#8b5a3c", "#6d3f2e", "#9a6b4b"]);
      const top = GROUND - h;
      R(x, top, w, h, c); R(x - 1, top, w + 2, 2, "#4a2c20");
      for (let y = top + 5; y < GROUND - 12; y += 8) for (let wx = x + 3; wx < x + w - 3; wx += 5) { window_(wx, y, 2, 4); R(wx - 1, y - 1, 4, 1, "#c8b49a"); }
      R(x + 3, GROUND - 9, 3, 7, "#3a2218");                               // door
      for (let s = 0; s < 4; s++) R(x + 2 - s, GROUND - 3 + s, 6 + s, 1, "#b39a82");   // stoop
      return w;
    };
    const tenement = (x) => {
      const w = between(r, 20, 28), h = between(r, 40, 56), c = pick(r, ["#a14a3a", "#b8673f", "#c9b48a", "#8e3b33", "#9c7a5b"]);
      const top = GROUND - h;
      R(x, top, w, h, c); R(x, top, w, 2, "#5a2e26");
      const floors = [];
      for (let y = top + 5; y < GROUND - 14; y += 7) { floors.push(y); for (let wx = x + 2; wx < x + w - 2; wx += 5) window_(wx, y, 2, 3); }
      const fx = x + Math.floor(w / 2) - 5;                                // fire escape
      floors.forEach((y, i) => { R(fx, y + 4, 11, 1, "#1b1b1b"); R(fx, y + 2, 1, 2, "#1b1b1b"); R(fx + 10, y + 2, 1, 2, "#1b1b1b");
        if (i < floors.length - 1) for (let k = 0; k < 6; k++) R(fx + 2 + k, y + 5 + k, 1, 1, "#1b1b1b"); });
      const awning = pick(r, [["#2e9e6e", "#f1f1f1"], ["#c0392b", "#f1f1f1"], ["#f2a541", "#7a3b12"], ["#3f88c5", "#f1f1f1"]]);
      for (let ax = x + 1; ax < x + w - 1; ax++) R(ax, GROUND - 12, 1, 3, awning[Math.floor((ax - x) / 2) % 2]);
      R(x + 2, GROUND - 8, w - 4, 6, night ? "#ffd56b" : "#3c4a52"); R(x + 3, GROUND - 7, 3, 5, "#2a1c15");
      if (r() < 0.5) { const tx = x + between(r, 2, w - 8);                 // water tower
        R(tx, top - 8, 6, 5, "#6b4a2b"); R(tx + 1, top - 9, 4, 1, "#4a321d"); R(tx + 2, top - 10, 2, 1, "#4a321d");
        R(tx, top - 3, 1, 3, "#2b2b2b"); R(tx + 5, top - 3, 1, 3, "#2b2b2b"); }
      return w;
    };
    const tower = (x, spire) => {
      const w = spire ? 20 : between(r, 14, 24), h = spire ? 66 : between(r, 50, 80), c = pick(r, ["#5c6b7a", "#7a8794", "#4a5563", "#8c7f6a", "#6a7380"]);
      const top = GROUND - h;
      R(x, top, w, h, c);
      for (let y = top + 3; y < GROUND - 3; y += 3) for (let wx = x + 2; wx < x + w - 2; wx += 3) R(wx, y, 2, 1, lit() ? "#ffd56b" : night ? "#252b40" : sky.glass);
      if (spire) { R(x + 3, top - 12, 14, 12, c); R(x + 6, top - 20, 8, 8, c); R(x + 8, top - 26, 4, 6, c); R(x + 9, top - 36, 2, 10, "#c8ccd2");
        if (night) R(x + 9, top - 37, 2, 1, "#ff5a5a"); }
      else if (r() < 0.4) R(x + 3, top - 6, w - 6, 6, c);                 // setback
      R(x + 2, GROUND - 6, w - 4, 6, night ? "#ffd56b" : "#2f3a45");      // lobby
      return w;
    };
    const spireAt = Math.floor(W * 0.62);
    for (let x = -3; x < W;) {
      let w;
      if (scene.block === "brownstones") w = brownstone(x);
      else if (scene.block === "midtown") w = tower(x, x <= spireAt && x + 24 > spireAt);
      else w = tenement(x);
      x += w + (scene.block === "brownstones" ? 0 : between(r, 0, 2));
    }

    // elevated train line
    if (scene.block === "elevated") {
      for (let x = 6; x < W; x += 26) { R(x, 64, 2, GROUND - 64 + 6, "#3d4a3f"); R(x - 1, 64, 4, 2, "#2c362e"); }
      R(0, 61, W, 3, "#3d4a3f"); R(0, 60, W, 1, "#56655a");
      for (let x = 0; x < W; x += 4) R(x, 64, 1, 2, "#2c362e");
    }

    // sidewalk, trees and lamps, road
    R(0, GROUND, W, 6, "#9a9a96");
    for (let x = 0; x < W; x += 8) R(x, GROUND, 1, 6, "#878783");
    R(0, GROUND + 6, W, 1, "#c8c8c0");
    R(0, GROUND + 7, W, H - GROUND - 7, "#2e2f33");
    for (let x = 0; x < W; x += 8) R(x, 111, 4, 1, "#e0b53a");
    const cross = Math.floor(W * 0.28);
    for (let x = cross; x < cross + 16; x += 3) R(x, GROUND + 8, 2, H - GROUND - 8, "#d9d9d4");
    for (let x = 12; x < W; x += 42) {
      if (scene.block === "brownstones" || scene.block === "tenements") {
        const leaf = scene.time === "sunset" ? ["#c9762e", "#a85a22"] : ["#3f8f4a", "#2f6e3a"];
        R(x + 18, GROUND - 6, 1, 7, "#4a3020"); R(x + 15, GROUND - 13, 7, 6, leaf[0]); R(x + 16, GROUND - 15, 5, 2, leaf[0]); R(x + 16, GROUND - 9, 5, 2, leaf[1]);
      }
      R(x, GROUND - 16, 1, 17, "#2a2a2a"); R(x - 1, GROUND - 17, 3, 1, "#2a2a2a");
      if (night) { R(x - 1, GROUND - 16, 3, 1, "#ffe28a"); for (let y = GROUND - 14; y < GROUND; y += 3) R(x - 2 + (y % 2), y, 1, 1, "#ffe28a55"); }
    }
  }

  // ---------- things that move ----------
  function vehicle(dir) {
    const roll = Math.random();
    const kind = roll < 0.55 ? "taxi" : roll < 0.85 ? "car" : "bus";
    const w = kind === "bus" ? 28 : 14;
    return {type: "vehicle", kind, dir, w, color: kind === "car" ? CAR[Math.floor(Math.random() * CAR.length)] : null,
            x: dir > 0 ? -w : W, y: dir > 0 ? 103 : 111, speed: (kind === "bus" ? 16 : 22 + Math.random() * 14) * dir};
  }
  function person() {
    const dir = Math.random() < 0.5 ? 1 : -1;
    const p = {type: "person", dir, x: dir > 0 ? -6 : W + 2, y: GROUND + 2 + Math.floor(Math.random() * 4), speed: (5 + Math.random() * 4) * dir, step: 0,
               skin: SKIN[Math.floor(Math.random() * SKIN.length)], hair: HAIR[Math.floor(Math.random() * HAIR.length)],
               shirt: SHIRT[Math.floor(Math.random() * SHIRT.length)], pants: Math.random() < 0.5 ? "#2b3550" : "#3b3b3b",
               dog: Math.random() < 0.2, bag: Math.random() < 0.25};
    return p;
  }
  function train() {
    const dir = Math.random() < 0.5 ? 1 : -1, len = 3 * 31;
    return {type: "train", dir, x: dir > 0 ? -len : W, y: 51, speed: 55 * dir, len};
  }

  function drawThing(t) {
    const R = (x, y, w, h, c) => { ctx.fillStyle = c; ctx.fillRect(Math.round(x), Math.round(y), w, h); };
    const night = scene.time === "night";
    if (t.type === "vehicle") {
      // drawn facing right; mirrored when driving left
      const X = (dx, w = 1) => t.dir > 0 ? t.x + dx : t.x + t.w - dx - w;
      const px = (dx, dy, w, h, c) => R(X(dx, w), t.y + dy, w, h, c);
      if (t.kind === "bus") {
        px(0, 0, 28, 7, "#e9eef2"); px(0, 5, 28, 1, "#1f5fae"); px(0, 0, 28, 1, "#1f5fae");
        for (let i = 2; i < 25; i += 4) px(i, 1, 3, 3, night ? "#ffe9a0" : "#8fc7e6");
        px(26, 1, 2, 4, "#8fc7e6"); px(4, 7, 3, 1, "#111"); px(21, 7, 3, 1, "#111");
        px(27, 6, 1, 1, "#fff6b0"); px(0, 6, 1, 1, "#e33");
      } else {
        const body = t.kind === "taxi" ? "#f7c600" : t.color;
        px(0, 3, 14, 3, body); px(3, 1, 8, 2, body);
        px(4, 1, 3, 2, "#8fc7e6"); px(8, 1, 2, 2, "#8fc7e6");
        if (t.kind === "taxi") { px(6, 0, 2, 1, "#fff3a0"); for (let i = 1; i < 13; i += 2) px(i, 4, 1, 1, "#1b1b1b"); }
        px(2, 6, 2, 1, "#111"); px(10, 6, 2, 1, "#111");
        px(13, 4, 1, 1, "#fff6b0"); px(0, 4, 1, 1, "#e33");
        if (night) px(14, 4, 3, 1, "#fff6b055");
      }
    } else if (t.type === "person") {
      const x = Math.round(t.x), y = t.y;
      R(x, y - 8, 2, 2, t.skin); R(x, y - 9, 2, 1, t.hair);
      R(x, y - 6, 2, 3, t.shirt);
      const stride = t.step % 2;
      R(x - stride, y - 3, 1, 3, t.pants); R(x + 1 + stride, y - 3, 1, 3, t.pants);
      if (t.bag) R(t.dir > 0 ? x - 1 : x + 2, y - 5, 1, 2, "#7a5230");
      if (t.dog) { const dx = x - t.dir * 6; R(dx, y - 2, 3, 2, "#8a6a4a"); R(dx + (t.dir > 0 ? 3 : -1), y - 3, 1, 2, "#8a6a4a");
                   R(dx + stride, y, 1, 1, "#5a4030"); R(dx + 2 - stride, y, 1, 1, "#5a4030");
                   for (let k = 1; k < 5; k++) R(x - t.dir * k + (t.dir > 0 ? 0 : 1), y - 4 + Math.floor(k / 2), 1, 1, "#444"); }
    } else if (t.type === "train") {
      for (let c = 0; c < 3; c++) {
        const cx = t.x + c * 31;
        R(cx, t.y, 30, 9, "#b8bcc2"); R(cx, t.y + 6, 30, 1, "#6c7178");
        for (let i = 2; i < 28; i += 4) R(cx + i, t.y + 2, 3, 3, night ? "#ffe9a0" : "#5f6b78");
        R(cx + 13, t.y + 2, 4, 6, "#6c7178");
      }
    }
  }

  function update(dt, now) {
    if (now > nextCar) { things.push(vehicle(Math.random() < 0.5 ? 1 : -1)); nextCar = now + 1.2 + Math.random() * 2.8; }
    if (now > nextPerson) { things.push(person()); nextPerson = now + 1.5 + Math.random() * 3; }
    if (scene.block === "elevated" && now > nextTrain) { things.push(train()); nextTrain = now + 14 + Math.random() * 10; }
    for (const t of things) { t.x += t.speed * dt; if (t.type === "person") t.step = Math.floor(now * 4); }
    things = things.filter(t => t.x > -120 && t.x < W + 120);
  }

  function frame(time) {
    const now = time / 1000;
    const dt = Math.min(0.25, now - (last || now)); last = now; acc += dt;
    if (acc >= 1 / FPS) { update(acc, now); acc = 0; render(); }
    requestAnimationFrame(frame);
  }
  function render() {
    ctx.drawImage(base, 0, 0);
    const order = {train: 0, person: 1, vehicle: 2};
    [...things].sort((a, b) => order[a.type] - order[b.type] || a.y - b.y).forEach(drawThing);
  }

  function resize() {
    W = Math.max(60, Math.ceil(H * window.innerWidth / window.innerHeight));
    canvas.width = W; canvas.height = H;
    paintStill();
    render();
  }

  function chooseScene(previous) {
    let next;
    do next = {block: BLOCKS[Math.floor(Math.random() * BLOCKS.length)], time: TIMES[Math.floor(Math.random() * TIMES.length)],
               seed: Math.floor(Math.random() * 1e9)};
    while (previous && next.block === previous.block && next.time === previous.time);
    try { sessionStorage.setItem("neighbor-scene", JSON.stringify(next)); } catch {}
    return next;
  }

  function start(target) {
    canvas = target; ctx = canvas.getContext("2d");
    try { scene = JSON.parse(sessionStorage.getItem("neighbor-scene")); } catch {}
    if (!scene || !BLOCKS.includes(scene.block)) scene = chooseScene();
    resize();
    // start with some traffic already on the street
    for (let i = 0; i < 4; i++) { const v = vehicle(i % 2 ? -1 : 1); v.x = Math.random() * W; things.push(v); }
    for (let i = 0; i < 5; i++) { const p = person(); p.x = Math.random() * W; things.push(p); }
    render();
    window.addEventListener("resize", resize);
    if (!reducedMotion) requestAnimationFrame(frame);
  }

  function newScene() {
    scene = chooseScene(scene);
    things = things.filter(t => t.type !== "train");
    nextTrain = 0;
    paintStill(); render();
    canvas.classList.remove("swap"); void canvas.offsetWidth; canvas.classList.add("swap");
  }

  window.NeighborCity = {start, newScene};
})();
