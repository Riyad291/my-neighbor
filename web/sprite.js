"use strict";
// Neighbor's 8-bit character, drawn pixel by pixel on a 32×32 canvas.
// New York is home to people from all over the world, so every new
// conversation brings a different neighbor: skin tone, hair, headwear,
// glasses and clothes are mixed at random.
//
// window.NeighborSprite = {draw(canvas, look, face), randomLook(previous)}
//   face = {mood: "idle"|"listening"|"thinking"|"speaking",
//           blink, look: -1|0|1 (where the eyes point), mouth: 0|1|2,
//           waves: 0..3, dots: 0..3}
(() => {
  const W = 32, H = 32, OX = 4, OY = 2;   // character drawn in a 24-wide box, offset
  const OUTLINE = "#0b1d1a", EYE_WHITE = "#ffffff", PUPIL = "#141414",
        MOUTH = "#6e2323", TONGUE = "#e07a7a", GLOW = "#dfedb1";

  const SKIN = ["#fbe6d6", "#ffdcc2", "#f3c39b", "#e2ab7f", "#c68652", "#a86b3d", "#8f5a33", "#5d3a22", "#3f2616"];
  const HAIR = [["#15110e", 5], ["#3a2418", 4], ["#6b4226", 2], ["#9b4a1c", 1], ["#d9b45e", 1], ["#b9b9b9", 2]];
  const CLOTH = ["#e4572e", "#3f88c5", "#f2a541", "#7d5ba6", "#2e9e6e", "#d94f8a", "#4c5b8a", "#e8e8e8", "#c9a227",
                 "#2b2b2b", "#8fbf3f", "#b0413e", "#5aa7a0"];
  // hair styles and headwear; beard, glasses and the rest are added separately
  const STYLES = ["short", "afro", "long", "buzz", "bald", "locs", "bun", "curly", "bob", "hijab", "turban", "kufi",
                  "ponytail", "cornrows", "durag", "cap", "beanie", "mohawk", "sidepart", "kippah", "braids", "puffs",
                  "hightop", "bantu", "headwrap", "pixie", "longcurly", "bandana", "hardhat", "flatcap", "topknot"];
  const OUTFITS = ["tee", "tee", "hoodie", "collar", "jacket", "scrubs", "sweater", "vest"];
  const BEARDABLE = ["short", "buzz", "bald", "turban", "kufi", "afro", "curly", "cornrows", "durag", "cap", "beanie",
                     "hightop", "bandana", "hardhat", "flatcap", "topknot",
                     "mohawk", "sidepart", "kippah"];
  const EARS_SHOW = ["short", "buzz", "bald", "afro", "curly", "turban", "kufi", "ponytail", "cornrows", "durag", "cap",
                     "beanie", "mohawk", "sidepart", "kippah", "bun", "puffs",
                     "hightop", "bantu", "headwrap", "pixie", "bandana", "hardhat", "flatcap", "topknot"];

  const pick = (list) => list[Math.floor(Math.random() * list.length)];
  const weighted = (list) => {
    let roll = Math.random() * list.reduce((sum, [, w]) => sum + w, 0);
    for (const [value, w] of list) if ((roll -= w) < 0) return value;
    return list[0][0];
  };
  function shade(hex, amount) {
    const n = parseInt(hex.slice(1), 16);
    const f = (v) => Math.max(0, Math.min(255, Math.round(v * (1 - amount))));
    return "#" + [n >> 16, (n >> 8) & 255, n & 255].map(f).map(v => v.toString(16).padStart(2, "0")).join("");
  }

  function randomLook(previous) {
    for (let tries = 0; tries < 20; tries++) {
      const style = pick(STYLES);
      const look = {
        style, skin: pick(SKIN), hair: weighted(HAIR), shirt: pick(CLOTH),
        wrap: pick(CLOTH.filter(c => c !== "#e8e8e8")),
        glasses: Math.random() < 0.25,
        beard: BEARDABLE.includes(style) && Math.random() < 0.45 ? pick(["full", "full", "goatee", "moustache"]) : false,
        outfit: pick(OUTFITS), trim: pick(CLOTH),
        earrings: EARS_SHOW.includes(style) && Math.random() < 0.3,
        headphones: !["hijab", "turban", "afro", "cap", "beanie", "puffs", "hightop", "headwrap", "hardhat", "flatcap", "longcurly"].includes(style) && Math.random() < 0.12,
        freckles: Math.random() < 0.12,
        elder: Math.random() < 0.2,                          // smile lines and gray hair
      };
      if (look.wrap === look.shirt || look.trim === look.shirt) continue;
      if (!previous || look.style !== previous.style || look.skin !== previous.skin) return look;
    }
    return randomLook();
  }

  function draw(canvas, look, face) {
    const grid = Array.from({length: H}, () => Array(W).fill(null));
    const set = (x, y, c) => { const X = x + OX, Y = y + OY; if (X >= 0 && X < W && Y >= 0 && Y < H) grid[Y][X] = c; };
    const row = (y, x0, x1, c) => { for (let x = x0; x <= x1; x++) set(x, y, c); };
    const skin = look.skin, skinDark = shade(skin, 0.18), wrap = look.wrap;
    const hair = look.elder && look.hair !== "#b9b9b9" ? "#c4c4c4" : look.hair;
    const brow = look.style === "hijab" ? "#2a1d15" : (hair === "#b9b9b9" ? "#8d8d8d" : hair);

    // shirt and neck
    row(22, 7, 16, look.shirt); row(23, 5, 18, look.shirt);
    for (let y = 24; y <= 29; y++) row(y, 3, 20, look.shirt);
    row(19, 10, 13, skinDark); row(20, 10, 13, skinDark); row(21, 10, 13, skinDark);
    row(22, 10, 13, skinDark); row(23, 11, 12, skinDark);
    const dark = shade(look.shirt, 0.25), trim = look.trim || "#e8e8e8";
    switch (look.outfit) {
      case "hoodie":                                         // hood around the neck, two strings
        row(21, 8, 15, dark); set(8, 22, dark); set(15, 22, dark); set(9, 23, dark); set(14, 23, dark);
        for (let y = 24; y <= 26; y++) { set(10, y, "#f1f1f1"); set(13, y, "#f1f1f1"); }
        row(27, 7, 16, dark); break;
      case "collar":                                         // button-up shirt
        row(22, 8, 9, "#f4f4f4"); row(22, 14, 15, "#f4f4f4"); set(9, 23, "#f4f4f4"); set(14, 23, "#f4f4f4");
        for (let y = 25; y <= 29; y += 2) set(12, y, dark); break;
      case "jacket":                                         // open jacket over a top
        for (let y = 23; y <= 29; y++) row(y, 9, 14, trim);
        for (let y = 24; y <= 29; y++) { set(8, y, dark); set(15, y, dark); } break;
      case "scrubs":                                         // V-neck, like a nurse or aide
        set(10, 24, skinDark); set(13, 24, skinDark); row(25, 11, 12, skinDark); set(16, 26, "#f4f4f4"); set(17, 26, "#f4f4f4"); break;
      case "sweater":
        row(26, 3, 20, trim); row(27, 3, 20, shade(trim, 0.2)); break;
      case "vest":                                           // safety vest, like a construction or transit worker
        for (let y = 23; y <= 29; y++) { row(y, 5, 8, "#ff8a1f"); row(y, 15, 18, "#ff8a1f"); }
        row(27, 5, 8, "#e8f060"); row(27, 15, 18, "#e8f060"); break;
    }
    // head and ears
    const head = [[5, 8, 15], [6, 7, 16], [17, 7, 16], [18, 8, 15]];
    for (const [y, a, b] of head) row(y, a, b, skin);
    for (let y = 7; y <= 16; y++) row(y, 6, 17, skin);
    for (let y = 10; y <= 12; y++) { set(5, y, skin); set(18, y, skin); }

    // hair or headwear
    const cap = () => { row(3, 8, 15, hair); row(4, 7, 16, hair); row(5, 6, 17, hair); row(6, 6, 17, hair);
                        row(7, 6, 7, hair); row(7, 16, 17, hair); set(6, 8, hair); set(17, 8, hair); };
    switch (look.style) {
      case "short": cap(); break;
      case "buzz": row(4, 8, 15, hair); row(5, 7, 16, hair); set(6, 6, hair); set(17, 6, hair); break;
      case "bald": break;
      case "afro":
        for (let y = -1; y <= 11; y++) for (let x = 2; x <= 21; x++) {
          const inside = ((x - 11.5) / 9.5) ** 2 + ((y - 5.5) / 6.8) ** 2 <= 1;
          if (inside && (y <= 6 || x <= 5 || x >= 18)) set(x, y, hair);
        }
        break;
      case "curly":
        cap(); for (let x = 7; x <= 16; x += 2) set(x, 2, hair);
        set(5, 6, hair); set(18, 6, hair); set(5, 8, hair); set(18, 8, hair); break;
      case "long":
        cap(); for (let y = 6; y <= 24; y++) { row(y, 4, 5, hair); row(y, 18, 19, hair); } break;
      case "bob":
        cap(); for (let y = 6; y <= 15; y++) { row(y, 4, 5, hair); row(y, 18, 19, hair); } break;
      case "locs":
        cap(); for (let y = 6; y <= 23; y++) for (const x of [3, 5, 18, 20]) if ((y + x) % 4 !== 0) set(x, y, hair);
        break;
      case "bun":
        cap(); row(0, 10, 13, hair); row(1, 9, 14, hair); row(2, 10, 13, hair); break;
      case "kufi":
        row(2, 8, 15, wrap); row(3, 7, 16, wrap); row(4, 6, 17, wrap); row(5, 6, 17, shade(wrap, 0.2));
        set(6, 6, hair); set(17, 6, hair); break;
      case "turban":
        row(-2, 9, 14, wrap); row(-1, 7, 16, wrap); row(0, 6, 17, wrap);
        for (let y = 1; y <= 6; y++) row(y, 5, 18, wrap);
        for (let i = 0; i <= 5; i++) { set(6 + i, i + 1, shade(wrap, 0.25)); set(17 - i, i + 1, shade(wrap, 0.25)); }
        row(-1, 10, 13, shade(wrap, -0.15));
        set(6, 7, hair); set(17, 7, hair); break;
      case "ponytail":
        cap(); for (let y = 6; y <= 14; y++) row(y, 18, 19, hair); row(5, 18, 19, look.wrap); break;
      case "cornrows": {
        cap(); const line = shade(hair, -0.6);
        for (let x = 8; x <= 15; x += 2) for (let y = 3; y <= 6; y++) set(x, y, (y % 2) ? line : hair);
        break;
      }
      case "durag":
        row(2, 8, 15, wrap); row(3, 7, 16, wrap); row(4, 6, 17, wrap); row(5, 6, 17, wrap); row(6, 6, 17, shade(wrap, 0.25));
        for (let y = 7; y <= 18; y++) { set(18, y, wrap); if (y > 9) set(19, y, shade(wrap, 0.2)); }
        break;
      case "cap":                                            // baseball cap, brim forward
        row(1, 9, 14, wrap); row(2, 7, 16, wrap); row(3, 6, 17, wrap); row(4, 6, 17, wrap); row(5, 6, 17, wrap);
        row(6, 4, 17, shade(wrap, 0.3)); set(11, 3, "#f1f1f1"); set(12, 3, "#f1f1f1"); set(6, 7, hair); set(17, 7, hair); break;
      case "beanie":
        row(-1, 11, 12, "#f1f1f1"); row(0, 9, 14, wrap); row(1, 7, 16, wrap); row(2, 6, 17, wrap); row(3, 6, 17, wrap);
        row(4, 5, 18, shade(wrap, 0.25)); row(5, 5, 18, shade(wrap, 0.25));
        for (let x = 6; x <= 17; x += 2) set(x, 2, shade(wrap, 0.12));
        set(6, 6, hair); set(17, 6, hair); break;
      case "mohawk":
        for (let y = -1; y <= 5; y++) row(y, 10, 13, hair);
        row(5, 7, 9, shade(skin, 0.3)); row(5, 14, 16, shade(skin, 0.3)); break;
      case "sidepart":
        cap(); set(9, 3, skin); set(9, 4, skin); row(5, 10, 13, shade(hair, -0.3)); set(6, 9, hair); set(17, 9, hair); break;
      case "kippah":
        row(4, 8, 15, hair); row(5, 7, 16, hair); set(6, 6, hair); set(17, 6, hair);
        row(2, 12, 15, wrap); row(3, 11, 16, wrap); break;
      case "braids": {
        cap(); const b2 = shade(hair, -0.4);
        for (let y = 7; y <= 25; y++) { set(4, y, (y % 3) ? hair : b2); set(19, y, (y % 3) ? hair : b2); }
        set(4, 26, wrap); set(19, 26, wrap); break;
      }
      case "hightop":                                        // high-top fade
        row(-2, 8, 15, hair); for (let y = -1; y <= 5; y++) row(y, 7, 16, hair);
        for (let y = -1; y <= 4; y += 2) for (let x = 8 + (y & 2 ? 1 : 0); x <= 15; x += 3) set(x, y, shade(hair, -0.35));
        row(6, 6, 7, shade(hair, -0.3)); row(6, 16, 17, shade(hair, -0.3)); set(6, 7, shade(hair, -0.3)); set(17, 7, shade(hair, -0.3)); break;
      case "bantu": {                                        // bantu knots
        row(4, 7, 16, hair); row(5, 6, 17, hair); row(6, 6, 17, hair);
        for (const [x, y] of [[7, 1], [11, 0], [15, 1], [5, 4], [18, 4]]) { row(y, x - 1, x + 1, hair); row(y + 1, x - 1, x + 1, hair); set(x, y - 1, hair); }
        for (let x = 7; x <= 16; x += 3) set(x, 4, skinDark);
        break;
      }
      case "headwrap": {                                     // tall patterned head wrap
        for (let y = -2; y <= 6; y++) row(y, y < 0 ? 8 : 5, y < 0 ? 15 : 18, wrap);
        const band = shade(wrap, 0.3);
        for (let y = -2; y <= 6; y++) for (let x = 5; x <= 18; x++) if ((x + y) % 4 === 0 && (y >= 0 || (x >= 8 && x <= 15))) set(x, y, band);
        row(-3, 10, 13, wrap); break;
      }
      case "pixie":
        cap(); row(7, 8, 11, hair); set(8, 8, hair); break;
      case "longcurly":
        for (let y = 1; y <= 24; y++) {
          const [a, b] = y < 4 ? [7, 16] : [3, 20];
          for (let x = a; x <= b; x++) if (!(x >= 6 && x <= 17 && y >= 7) && ((x + y) % 5 || y < 4)) set(x, y, hair);
        }
        row(4, 6, 17, hair); row(5, 6, 17, hair); row(6, 6, 17, hair); break;
      case "bandana":
        cap(); row(4, 6, 17, wrap); row(5, 6, 17, wrap); set(18, 5, wrap); set(19, 6, wrap); set(19, 4, wrap);
        for (let x = 7; x <= 16; x += 3) set(x, 4, "#f1f1f1"); break;
      case "hardhat":                                        // construction hard hat
        row(0, 9, 14, "#f2c230"); row(1, 7, 16, "#f2c230"); row(2, 6, 17, "#f2c230"); row(3, 6, 17, "#f2c230");
        row(4, 4, 19, "#d9a91e"); row(1, 11, 12, "#d9a91e"); set(6, 5, hair); set(17, 5, hair); break;
      case "flatcap":                                        // newsboy / flat cap
        row(1, 8, 16, wrap); row(2, 6, 17, wrap); row(3, 5, 18, wrap); row(4, 4, 17, shade(wrap, 0.3));
        set(6, 5, hair); set(17, 5, hair); set(6, 6, hair); set(17, 6, hair); break;
      case "topknot":
        row(4, 8, 15, hair); row(5, 7, 16, hair); set(6, 6, hair); set(17, 6, hair);
        row(0, 10, 13, hair); row(1, 10, 13, hair); row(2, 11, 12, hair); row(3, 11, 12, wrap); break;
      case "puffs":                                          // two afro puffs
        cap();
        for (const cx of [5, 18]) for (let y = 0; y <= 5; y++) for (let x = cx - 3; x <= cx + 3; x++)
          if ((x - cx) ** 2 + (y - 2.5) ** 2 <= 9) set(x, y, hair);
        row(3, 7, 8, wrap); row(3, 15, 16, wrap); break;
      case "hijab": {
        for (let y = 1; y <= 24; y++) {
          const span = y === 1 ? [8, 15] : y === 2 ? [6, 17] : y <= 21 ? [4, 19] : [2, 21];
          row(y, span[0], span[1], wrap);
        }
        const face = [[6, 8, 15], [7, 7, 16]];
        for (const [y, a, b] of face) row(y, a, b, skin);
        for (let y = 8; y <= 16; y++) row(y, 7, 16, skin);
        row(17, 8, 15, skin); row(18, 9, 14, skin);
        row(2, 8, 15, shade(wrap, 0.15));
        break;
      }
    }
    if (look.beard) {
      const b = hair === "#b9b9b9" ? hair : shade(hair, -0.05);
      if (look.beard === true || look.beard === "full") {
        for (let y = 13; y <= 15; y++) { set(6, y, b); set(17, y, b); }
        row(15, 7, 9, b); row(15, 14, 16, b); row(16, 7, 16, b); row(17, 7, 16, b); row(18, 8, 15, b); row(19, 10, 13, b);
      } else if (look.beard === "goatee") { row(16, 10, 13, b); row(17, 10, 13, b); row(18, 11, 12, b); }
      row(14, 9, 14, b);                       // moustache
    }
    if (look.elder) { set(6, 10, skinDark); set(17, 10, skinDark); set(9, 14, skinDark); set(14, 14, skinDark); row(7, 8, 9, skinDark); }
    if (look.freckles) for (const [x, y] of [[8, 12], [10, 13], [14, 12], [15, 13]]) set(x, y, shade(skin, 0.28));
    if (look.earrings) { set(5, 13, "#f2c94c"); set(18, 13, "#f2c94c"); }
    if (look.headphones) {
      const h = "#2b2b2b"; row(1, 8, 15, h); set(7, 2, h); set(16, 2, h); for (let y = 3; y <= 8; y++) { set(5, y, h); set(18, y, h); }
      for (let y = 9; y <= 12; y++) { row(y, 4, 5, h); row(y, 18, 19, h); } set(4, 10, look.trim || "#e4572e"); set(19, 10, look.trim || "#e4572e");
    }

    // ---------- face ----------
    const raised = face.mood === "listening" ? -1 : 0;
    row(8 + raised, 7, 9, brow); row(8 + raised, 14, 16, brow);
    if (face.blink) { row(10, 7, 9, skinDark); row(10, 14, 16, skinDark); }
    else {
      row(9, 7, 9, EYE_WHITE); row(10, 7, 9, EYE_WHITE); row(9, 14, 16, EYE_WHITE); row(10, 14, 16, EYE_WHITE);
      const up = face.mood === "thinking";
      for (const x0 of [8, 15]) {
        set(x0 + face.look, 9, PUPIL);
        if (!up) set(x0 + face.look, 10, PUPIL);
      }
    }
    if (look.glasses) {
      const g = "#2b2b2b";
      for (const [a, b] of [[6, 10], [13, 17]]) { for (let y = 9; y <= 10; y++) { set(a, y, g); set(b, y, g); } row(11, a, b, g); }
      row(9, 11, 12, g);
    }
    set(12, 12, skinDark); set(12, 13, skinDark);                 // nose
    const m = face.mood === "speaking" ? face.mouth : -1;
    if (m === 2) { row(14, 10, 13, MOUTH); row(15, 10, 13, MOUTH); row(16, 11, 12, TONGUE); }
    else if (m === 1) { row(15, 10, 13, MOUTH); row(14, 11, 12, MOUTH); }
    else if (face.mood === "listening") { row(15, 11, 12, MOUTH); }
    else { set(9, 14, MOUTH); row(15, 10, 13, MOUTH); set(14, 14, MOUTH); }   // gentle smile

    // dark outline around everything drawn so far
    const filled = grid.map(r => r.map(Boolean));
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      if (filled[y][x]) continue;
      if ((filled[y - 1] && filled[y - 1][x]) || (filled[y + 1] && filled[y + 1][x]) || filled[y][x - 1] || filled[y][x + 1])
        grid[y][x] = OUTLINE;
    }

    // ---------- effects (no outline) ----------
    const abs = (x, y, c) => { if (x >= 0 && x < W && y >= 0 && y < H) grid[y][x] = c; };
    for (let i = 0; i < face.waves; i++) {               // listening: sound coming in at both ears
      const reach = 1 + i, dx = 2 + i * 2;
      for (let y = 11 - reach; y <= 11 + reach; y++) {
        const edge = y === 11 - reach || y === 11 + reach ? 1 : 0;
        abs(OX + 5 - dx + edge, y + OY, GLOW);
        abs(OX + 18 + dx - edge, y + OY, GLOW);
      }
    }
    for (let i = 0; i < face.dots; i++) {                  // thinking: dots above the head
      const x = 24 + i * 3;
      abs(x, 2, GLOW); abs(x + 1, 2, GLOW); abs(x, 3, GLOW); abs(x + 1, 3, GLOW);
    }

    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, W, H);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++)
      if (grid[y][x]) { ctx.fillStyle = grid[y][x]; ctx.fillRect(x, y, 1, 1); }
  }

  window.NeighborSprite = {draw, randomLook, width: W, height: H};
})();
