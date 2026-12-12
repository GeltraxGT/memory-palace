/* Memory Palace demo — in-browser simulation mirroring the core rules
 * in CONTRACT.md. Self-contained: no network, no external resources.
 *
 * Mirrored rules:
 *   placement  highest keyword overlap (ties: lexicographically smallest
 *              room name); no overlap -> lazily created "attic"
 *   walk       BFS from best-overlap room (else first room
 *              lexicographically), max 3 edges
 *   score      overlap_fraction * strength * 0.7 ** distance
 *   decay      strength *= 0.5 ** (ticks / 100); below 0.05 forgotten
 *   rehearse   strength += 0.5, rehearsals += 1
 */
"use strict";

var HALF_LIFE = 100.0;
var FORGET_THRESHOLD = 0.05;
var MAX_STEPS = 3;
var TOP_K = 5;

var STOPWORDS = new Set(("a an and are as at be by for from in into is it of " +
  "on or that the their this to was with").split(" "));

function tokenize(text) {
  var out = new Set();
  var parts = String(text).toLowerCase().match(/[a-z0-9]+/g) || [];
  parts.forEach(function (w) { if (!STOPWORDS.has(w)) out.add(w); });
  return out;
}

var ROOM_DEFS = [
  { name: "kitchen",     keywords: "kitchen recipe cooking soup bread oven",
    adjacent: ["library", "workshop"] },
  { name: "library",     keywords: "library book reading history poem archive",
    adjacent: ["kitchen", "observatory", "hall"] },
  { name: "observatory", keywords: "observatory star telescope moon planet sky",
    adjacent: ["library", "attic", "garden"] },
  { name: "attic",       keywords: "",
    adjacent: ["observatory", "harbour"] },
  { name: "workshop",    keywords: "workshop tool repair wood metal build",
    adjacent: ["kitchen", "hall"] },
  { name: "hall",        keywords: "hall meeting guest music story",
    adjacent: ["workshop", "library", "garden"] },
  { name: "garden",      keywords: "garden plant seed rain soil flower",
    adjacent: ["hall", "observatory", "harbour"] },
  { name: "harbour",     keywords: "harbour boat tide sail dock",
    adjacent: ["garden", "attic"] }
];

var SEED_MEMORIES = [
  "Tomato soup recipe: simmer slowly, finish with basil",
  "Bread oven timing for a crisp crust",
  "Cooking soup for the meeting guests",
  "Reading history of the harbour town in an old book",
  "Archive of letters about the old observatory",
  "Star chart notes from the telescope night",
  "Planet positions copied from the sky almanac",
  "Repair the wooden chair with hand tools",
  "Metal hinge build for the workshop door",
  "Music story told to guests in the hall",
  "Seed packets sorted before spring rain",
  "Soil test results for the flower beds",
  "Poem about the moon over the garden",
  "Boat sail repair before the tide turns",
  "Dock meeting notes with the harbour guest",
  "Grandmother's silver locket, kept safe"
];

var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

var state = null;

function freshState() {
  var rooms = {};
  ROOM_DEFS.forEach(function (def) {
    rooms[def.name] = {
      name: def.name,
      keywords: tokenize(def.keywords),
      adjacent: def.adjacent.slice()
    };
  });
  var s = {
    rooms: rooms,
    memories: [],       // {id, text, keywords, room, strength, rehearsals}
    nextId: 1,
    tick: 0,
    selectedId: null,
    agentRoom: "hall",
    walking: false,
    lastHits: {}        // memory id -> {score, distance, path}
  };
  SEED_MEMORIES.forEach(function (text) { placeMemory(s, text); });
  return s;
}

function overlapCount(a, b) {
  var n = 0;
  a.forEach(function (w) { if (b.has(w)) n += 1; });
  return n;
}

/* Placement by overlap; ties lexicographically smallest; none -> attic. */
function placeMemory(s, text) {
  var keywords = tokenize(text);
  var best = null, bestScore = 0;
  Object.keys(s.rooms).sort().forEach(function (name) {
    var score = overlapCount(keywords, s.rooms[name].keywords);
    if (score > bestScore) { bestScore = score; best = name; }
  });
  var room = bestScore > 0 ? best : "attic";
  var memory = {
    id: "m" + s.nextId++, text: text, keywords: keywords, room: room,
    strength: 1.0, rehearsals: 0
  };
  s.memories.push(memory);
  return memory;
}

/* BFS walk. Returns {hits, visited, examined, start}. */
function walk(s, queryText) {
  var query = tokenize(queryText);
  var names = Object.keys(s.rooms).sort();
  var start = names[0], bestScore = 0;
  names.forEach(function (name) {
    var score = overlapCount(query, s.rooms[name].keywords);
    if (score > bestScore) { bestScore = score; start = name; }
  });

  var distance = {}, path = {}, visited = [], queue = [start];
  distance[start] = 0; path[start] = [start];
  while (queue.length) {
    var room = queue.shift();
    visited.push(room);
    if (distance[room] >= MAX_STEPS) continue;
    s.rooms[room].adjacent.slice().sort().forEach(function (next) {
      if (!(next in distance)) {
        distance[next] = distance[room] + 1;
        path[next] = path[room].concat(next);
        queue.push(next);
      }
    });
  }

  var examined = 0, hits = [];
  s.memories.forEach(function (memory) {
    if (!(memory.room in distance)) return;
    examined += 1;
    var fraction = query.size === 0
      ? 0 : overlapCount(query, memory.keywords) / query.size;
    var score = fraction * memory.strength *
      Math.pow(0.7, distance[memory.room]);
    if (score > 0) {
      hits.push({ memory: memory, score: score,
                  distance: distance[memory.room], path: path[memory.room] });
    }
  });
  hits.sort(function (a, b) {
    return b.score - a.score ||
      (a.memory.id < b.memory.id ? -1 : 1);
  });
  return { hits: hits.slice(0, TOP_K), visited: visited,
           distance: distance, examined: examined, start: start,
           query: query };
}

/* Decay + forgetting. Returns forgotten ids, sorted. */
function advance(s, ticks) {
  var factor = Math.pow(0.5, ticks / HALF_LIFE);
  var forgotten = [];
  s.memories = s.memories.filter(function (memory) {
    memory.strength *= factor;
    if (memory.strength < FORGET_THRESHOLD) {
      forgotten.push(memory.id);
      return false;
    }
    return true;
  });
  s.tick += ticks;
  return forgotten.sort();
}

/* ---------- rendering ---------- */

var els = {};
["loading", "app", "plan", "agent", "query", "walk", "decay", "tick-out",
 "rehearse", "reset", "selected", "new-memory", "place", "status",
 "walk-meta", "results", "log"].forEach(function (id) {
  els[id] = document.getElementById(id);
});

function strengthWord(strength) {
  if (strength >= 0.8) return "strong";
  if (strength >= 0.35) return "steady";
  if (strength >= 0.12) return "fading";
  return "faint, near forgetting";
}

function setStatus(text) { els.status.textContent = text; }

function logEvent(text, className) {
  var li = document.createElement("li");
  li.textContent = text;
  if (className) li.className = className;
  els.log.prepend(li);
  while (els.log.children.length > 14) els.log.lastChild.remove();
}

function roomElement(name) {
  return els.plan.querySelector('[data-room="' + name + '"]');
}

function moveAgent(roomName) {
  state.agentRoom = roomName;
  var room = roomElement(roomName);
  if (!room) return;
  els.agent.style.left = (room.offsetLeft + room.offsetWidth - 38) + "px";
  els.agent.style.top = (room.offsetTop + 16) + "px";
  els.agent.setAttribute("aria-label", "Agent is in the " + roomName);
}

function render(visitedOrder) {
  visitedOrder = visitedOrder || {};
  // Remove old rooms, keep the agent token.
  Array.prototype.slice.call(els.plan.querySelectorAll(".room"))
    .forEach(function (node) { node.remove(); });

  Object.keys(state.rooms).sort(function (a, b) {
    var order = ROOM_DEFS.map(function (d) { return d.name; });
    return order.indexOf(a) - order.indexOf(b);
  }).forEach(function (name) {
    var room = state.rooms[name];
    var section = document.createElement("section");
    section.className = "room" + (name in visitedOrder ? " visited" : "");
    section.dataset.room = name;
    section.style.gridArea = name;
    section.setAttribute("aria-label", name + " room");

    var heading = document.createElement("h3");
    var title = document.createElement("span");
    title.textContent = name;
    heading.appendChild(title);
    if (name in visitedOrder) {
      var badge = document.createElement("span");
      badge.className = "visit-badge";
      badge.textContent = "visited · step " + (visitedOrder[name] + 1);
      heading.appendChild(badge);
    }
    section.appendChild(heading);

    var doors = document.createElement("p");
    doors.className = "doors";
    doors.textContent = "Doors: " + room.adjacent.join(", ");
    section.appendChild(doors);

    if (room.keywords.size) {
      var kw = document.createElement("p");
      kw.className = "room-keywords";
      kw.textContent = "Room keywords: " +
        Array.from(room.keywords).sort().join(" ");
      section.appendChild(kw);
    }

    var memories = state.memories.filter(function (m) {
      return m.room === name;
    });
    if (!memories.length) {
      var empty = document.createElement("p");
      empty.className = "empty";
      empty.textContent = "No memories here.";
      section.appendChild(empty);
    }
    memories.forEach(function (memory) {
      section.appendChild(memoryCard(memory));
    });
    els.plan.appendChild(section);
  });

  moveAgent(state.agentRoom);
  updateSelection();
}

function memoryCard(memory) {
  var hit = state.lastHits[memory.id];
  var button = document.createElement("button");
  button.type = "button";
  button.className = "memory" +
    (hit ? " hit" : "") +
    (state.selectedId === memory.id ? " selected" : "");
  button.dataset.memoryId = memory.id;
  button.style.opacity = String(0.45 + 0.55 * Math.min(memory.strength, 1));
  button.setAttribute("aria-pressed",
    state.selectedId === memory.id ? "true" : "false");
  button.setAttribute("aria-label",
    memory.text + ". In the " + memory.room + ". Strength " +
    memory.strength.toFixed(2) + ", " + strengthWord(memory.strength) +
    ". Rehearsed " + memory.rehearsals + " times." +
    (hit ? " Hit in the last walk, score " + hit.score.toFixed(3) + "." : ""));

  var text = document.createElement("span");
  text.className = "mem-text";
  text.textContent = memory.text;
  button.appendChild(text);

  var meta = document.createElement("span");
  meta.className = "mem-meta";
  meta.textContent = memory.id + " · strength " +
    memory.strength.toFixed(2) + " (" + strengthWord(memory.strength) +
    ") · rehearsed ×" + memory.rehearsals;
  button.appendChild(meta);

  var bar = document.createElement("span");
  bar.className = "strength-bar";
  bar.setAttribute("aria-hidden", "true");
  var fill = document.createElement("span");
  fill.style.width = Math.round(Math.min(memory.strength, 1) * 100) + "%";
  bar.appendChild(fill);
  button.appendChild(bar);

  if (hit) {
    var badge = document.createElement("span");
    badge.className = "hit-badge";
    badge.textContent = "★ Hit · score " + hit.score.toFixed(3) +
      " · distance " + hit.distance;
    button.appendChild(badge);
  }

  button.addEventListener("click", function () {
    selectMemory(memory.id, true);
  });
  return button;
}

function selectedMemory() {
  return state.memories.find(function (m) {
    return m.id === state.selectedId;
  }) || null;
}

function updateSelection() {
  var memory = selectedMemory();
  els.rehearse.disabled = !memory;
  els.selected.textContent = memory
    ? "Selected " + memory.id + " in the " + memory.room + ": “" +
      memory.text + "” — strength " + memory.strength.toFixed(2) +
      " (" + strengthWord(memory.strength) + "), rehearsed ×" +
      memory.rehearsals + "."
    : "No memory selected. Tab to a memory card (or click one) to " +
      "select it, then rehearse it to strengthen it.";
}

function selectMemory(id, announce) {
  state.selectedId = id;
  render(currentVisited);
  var card = els.plan.querySelector('[data-memory-id="' + id + '"]');
  if (card && document.activeElement &&
      document.activeElement.classList.contains("memory")) {
    card.focus();
  }
  if (announce && selectedMemory()) {
    setStatus("Selected " + id + " in the " + selectedMemory().room +
      ". Press “Rehearse selected memory” to strengthen it by 0.5.");
  }
}

/* ---------- interactions ---------- */

var currentVisited = {};

function sleep(ms) {
  return new Promise(function (resolve) { setTimeout(resolve, ms); });
}

async function runWalk() {
  if (state.walking) return;
  var queryText = els.query.value.trim();
  if (!tokenize(queryText).size) {
    setStatus("Type at least one keyword first — an empty query scores " +
      "everything zero and finds nothing.");
    els.query.focus();
    return;
  }
  state.walking = true;
  els.walk.disabled = true;
  state.lastHits = {};
  els.results.innerHTML = "";

  var result = walk(state, queryText);
  var stepDelay = reducedMotion.matches ? 0 : 650;
  currentVisited = {};

  setStatus("Walking for “" + queryText + "” — starting in the " +
    result.start + " (best keyword overlap), breadth-first, at most " +
    MAX_STEPS + " doors deep.");
  logEvent("Walk for “" + queryText + "” from the " + result.start + ".");

  for (var i = 0; i < result.visited.length; i++) {
    var room = result.visited[i];
    currentVisited[room] = i;
    // Light up this room's hits as the agent arrives.
    result.hits.forEach(function (hit) {
      if (hit.memory.room === room) state.lastHits[hit.memory.id] = hit;
    });
    render(currentVisited);
    moveAgent(room);
    setStatus("Step " + (i + 1) + " of " + result.visited.length +
      ": agent in the " + room + " (distance " + result.distance[room] +
      " from the " + result.start + ").");
    if (stepDelay) await sleep(stepDelay);
  }

  els["walk-meta"].textContent =
    "Visited " + result.visited.join(" → ") + ". Examined " +
    result.examined + " of " + state.memories.length +
    " memories; " + result.hits.length + " hit" +
    (result.hits.length === 1 ? "" : "s") + " (top " + TOP_K +
    ", zero scores excluded). Walking did not change any strength.";

  result.hits.forEach(function (hit) {
    var li = document.createElement("li");
    var score = document.createElement("span");
    score.className = "score";
    score.textContent = hit.score.toFixed(3);
    li.appendChild(score);
    li.appendChild(document.createTextNode(
      " — “" + hit.memory.text + "” (" + hit.memory.id + ", " +
      hit.memory.room + ", distance " + hit.distance + ", path " +
      hit.path.join(" → ") + ", strength " +
      hit.memory.strength.toFixed(2) + ")"));
    els.results.appendChild(li);
  });
  if (!result.hits.length) {
    var li = document.createElement("li");
    li.textContent = "No hits: no visited memory shares a keyword " +
      "with the query. Try other keywords, or place a matching memory.";
    els.results.appendChild(li);
  }

  setStatus(result.hits.length
    ? "Walk complete. Best hit: “" + result.hits[0].memory.text +
      "” with score " + result.hits[0].score.toFixed(3) + " in the " +
      result.hits[0].memory.room + "."
    : "Walk complete with no hits. The agent visited " +
      result.visited.join(", ") + ".");
  state.walking = false;
  els.walk.disabled = false;
}

function onDecay() {
  var target = Number(els.decay.value);
  if (target < state.tick) {
    els.decay.value = String(state.tick);
    setStatus("Time only moves forward in the palace (now tick " +
      state.tick + "). Use Reset to start over.");
    return;
  }
  if (target === state.tick) return;
  var delta = target - state.tick;
  var before = {};
  state.memories.forEach(function (m) { before[m.id] = m; });
  var forgotten = advance(state, delta);
  els["tick-out"].textContent = "tick " + state.tick;
  // Hits from an earlier walk no longer reflect current strengths.
  state.lastHits = {};
  if (state.selectedId && forgotten.indexOf(state.selectedId) !== -1) {
    state.selectedId = null;
  }
  render(currentVisited);
  if (forgotten.length) {
    forgotten.forEach(function (id) {
      logEvent("Forgotten at tick " + state.tick + ": " + id + " “" +
        before[id].text + "” fell below strength " + FORGET_THRESHOLD +
        " and was removed from the " + before[id].room + ".", "forgotten");
    });
    setStatus("Advanced " + delta + " ticks to tick " + state.tick +
      ". Forgotten: " + forgotten.join(", ") + " (" + forgotten.length +
      " removed). " + state.memories.length + " memories remain.");
  } else {
    setStatus("Advanced " + delta + " ticks to tick " + state.tick +
      ". All " + state.memories.length + " memories survive; strengths " +
      "were multiplied by " +
      Math.pow(0.5, delta / HALF_LIFE).toFixed(3) + ".");
  }
  logEvent("Time advanced to tick " + state.tick + " (+" + delta + ").");
}

function onRehearse() {
  var memory = selectedMemory();
  if (!memory) return;
  memory.strength += 0.5;
  memory.rehearsals += 1;
  render(currentVisited);
  setStatus("Rehearsed " + memory.id + " in the " + memory.room +
    ": strength is now " + memory.strength.toFixed(2) + " (" +
    strengthWord(memory.strength) + "), rehearsed ×" +
    memory.rehearsals + ". It will survive longer against decay.");
  logEvent("Rehearsed " + memory.id + " → strength " +
    memory.strength.toFixed(2) + ".");
}

function onPlace() {
  var text = els["new-memory"].value.trim();
  if (!text) {
    setStatus("Write the memory first, then place it.");
    els["new-memory"].focus();
    return;
  }
  var memory = placeMemory(state, text);
  els["new-memory"].value = "";
  state.selectedId = memory.id;
  render(currentVisited);
  var overlap = overlapCount(memory.keywords,
    state.rooms[memory.room].keywords);
  setStatus(overlap > 0
    ? "Placed " + memory.id + " in the " + memory.room +
      " (highest keyword overlap, " + overlap + " shared keyword" +
      (overlap === 1 ? "" : "s") + "). Strength 1.00 (strong)."
    : "Placed " + memory.id + " in the attic: no room shares a keyword " +
      "with it. Strength 1.00 (strong).");
  logEvent("Placed " + memory.id + " in the " + memory.room + ".");
}

function onReset() {
  state = freshState();
  currentVisited = {};
  els.decay.value = "0";
  els["tick-out"].textContent = "tick 0";
  els.results.innerHTML = "";
  els["walk-meta"].textContent = "No walk yet.";
  els.log.innerHTML = "";
  render(currentVisited);
  setStatus("Palace reset to tick 0 with " + state.memories.length +
    " freshly placed memories, all at strength 1.00 (strong).");
  logEvent("Palace reset. Memories placed by keyword overlap.");
}

/* ---------- wiring + boot ---------- */

els.walk.addEventListener("click", runWalk);
els.query.addEventListener("keydown", function (event) {
  if (event.key === "Enter") runWalk();
});
document.querySelectorAll(".chip").forEach(function (chip) {
  chip.addEventListener("click", function () {
    els.query.value = chip.dataset.query;
    runWalk();
  });
});
els.decay.addEventListener("input", onDecay);
els.rehearse.addEventListener("click", onRehearse);
els.place.addEventListener("click", onPlace);
els["new-memory"].addEventListener("keydown", function (event) {
  if (event.key === "Enter") onPlace();
});
els.reset.addEventListener("click", onReset);

document.addEventListener("keydown", function (event) {
  var tag = document.activeElement && document.activeElement.tagName;
  if (event.key === "/" && tag !== "INPUT" && tag !== "TEXTAREA") {
    event.preventDefault();
    els.query.focus();
    els.query.select();
  }
  // Arrow keys move between memory cards.
  if ((event.key === "ArrowDown" || event.key === "ArrowUp") &&
      document.activeElement &&
      document.activeElement.classList.contains("memory")) {
    var cards = Array.prototype.slice.call(
      els.plan.querySelectorAll(".memory"));
    var index = cards.indexOf(document.activeElement);
    var next = event.key === "ArrowDown" ? index + 1 : index - 1;
    if (cards[next]) {
      event.preventDefault();
      cards[next].focus();
    }
  }
});

window.addEventListener("resize", function () {
  if (state) moveAgent(state.agentRoom);
});

function boot() {
  state = freshState();
  render(currentVisited);
  logEvent("Palace opened: " + state.memories.length +
    " memories placed by keyword overlap (one had no match and " +
    "went to the attic).");
  // Loading state first; reveal once the palace is built.
  var delay = reducedMotion.matches ? 0 : 350;
  setTimeout(function () {
    els.loading.hidden = true;
    els.app.hidden = false;
    document.body.dataset.ready = "true";
    moveAgent(state.agentRoom);
  }, delay);
}

/* Small read-only handle for smoke tests; not part of the demo UI. */
window.__palaceDemo = {
  snapshot: function () {
    return {
      tick: state.tick,
      memories: state.memories.map(function (m) {
        return { id: m.id, room: m.room, strength: m.strength,
                 rehearsals: m.rehearsals };
      }),
      agentRoom: state.agentRoom,
      ready: document.body.dataset.ready === "true"
    };
  }
};

boot();
