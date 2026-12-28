"use strict";
{
  const E = HabitEngine, S = HabitSample, API = window.HABITS_API || "";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const pc = (v) => Math.round(v * 100) + "%";
  const num = (v) => Math.round(v).toLocaleString("en-US");
  const many = (n, one, more = one + "s") => `${num(n)} ${num(n) === "1" ? one : more}`;
  const day = (ms) => new Date(ms).toLocaleDateString("en-US", { month: "short", day: "numeric" });
  const clock = (ms) => `${Math.floor(ms / 60000)}:${String(Math.floor(ms / 1000) % 60).padStart(2, "0")}`;

  /* say(rate): the finding. chance: what one chance is. tries: options, never one "correct" answer. */
  const TEXT = {
    "first-death": {
      name: "Dying first", say: (r) => `You die first in ${r} of rounds`, chance: "round", chances: "rounds with a death",
      how: "Counts rounds where you were the first of all ten players to die. Rounds with two deaths at the same instant are left out.",
      tries: ["Let a drone, flash or smoke go before you peek.", "Take the first fight only when a teammate can see you and trade.", "Hold one more second at the start of a push and let the defender move first."],
    },
    untraded: {
      name: "Dying untraded", say: (r) => `${r} of your deaths go untraded`, chance: "death", chances: "deaths",
      how: "A death is untraded when no teammate kills your killer within 5 seconds. Deaths as the last player alive are left out, because nobody could trade them.",
      tries: ["Play one angle closer to a teammate.", "Call the fight before you take it so someone can swing with you.", "On a far lurk, wait for contact on the other side before you peek."],
    },
    "give-back": {
      name: "Giving the first kill back", say: (r) => `You die within 10 seconds of ${r} of your first kills`, chance: "first kill", chances: "first kills",
      how: "Counts rounds where you got the first kill of the round, then died within 10 seconds of it.",
      tries: ["After the first kill, fall back to a teammate and make them come to you.", "Save your escape ability for the moment after the kill.", "Change angle before the next peek."],
    },
    alone: {
      name: "Dying far from teammates", say: (r) => `${r} of your deaths are far from every teammate`, chance: "death", chances: "deaths with a teammate still alive",
      how: "Measures the distance to your nearest living teammate when you died, and counts it when that is more than about 20 meters. Deaths where Riot gives no positions are left out.",
      tries: ["Before you hold an angle alone, check who could reach you in a few seconds.", "Lurk later in the round, once the other team has moved.", "If you're the only one on a flank, leave a trap or camera there and rejoin."],
    },
    "plant-death": {
      name: "Dying right after the plant", say: (r) => `You die within 10 seconds of ${r} of your team's plants`, chance: "plant", chances: "plants you were alive for",
      how: "Counts attack rounds where you were alive when your team planted, then died within 10 seconds.",
      tries: ["Pick your post-plant spot before the spike goes down.", "Stay out of sight and let the timer bring them to you.", "Fight at the same time as a teammate, not before them."],
    },
    careless: {
      name: "Dying with a big lead", say: (r) => `You die in ${r} of rounds where your team is two players up`, chance: "round", chances: "rounds two or more players up",
      how: "Counts rounds where your team led by two or more living players while you were alive, and you then died while that lead stood.",
      tries: ["Two players up, hold crossfires and let them come.", "Move in pairs when you have to clear space.", "Check the clock: if time is on your side, you don't need the kill."],
    },
    "quiet-attack": {
      name: "Quiet attack rounds", say: (r) => `You have no impact in ${r} of attack rounds`, chance: "attack round", chances: "attack rounds",
      how: "A round is quiet when you got no kill and no assist, did not survive, and were not traded within 5 seconds.",
      tries: ["Use your abilities before the fight starts, not after.", "Go in second so a trade is always possible.", "Pick a job for the round in the buy phase: entry, flank watch or plant."],
    },
    "quiet-defense": {
      name: "Quiet defense rounds", say: (r) => `You have no impact in ${r} of defense rounds`, chance: "defense round", chances: "defense rounds",
      how: "A round is quiet when you got no kill and no assist, did not survive, and were not traded within 5 seconds.",
      tries: ["Give up space earlier and fight from the retake.", "Set up a crossfire with the player on your site.", "Change your position every couple of rounds."],
    },
    "off-buy": {
      name: "Buying out of step", say: (r) => `You buy out of step in ${r} of rounds`, chance: "round", chances: "gun rounds",
      how: "Counts rounds where your team bought (middle loadout of 3,900 credits or more) and you had the money but stayed under 2,000, or where your team saved (2,000 or less) and you spent your way to 3,900 or more. Pistol rounds and overtime are left out.",
      tries: ["Check your team's credits before you buy.", "Ask for a drop, or offer one, before saving alone.", "Say in the buy phase whether you're saving or forcing."],
    },
    "lost-lead": {
      name: "Losing after the first kill", say: (r) => `Your team loses ${r} of rounds after getting the first kill`, chance: "round", chances: "rounds with the first kill", team: true,
      how: "Counts rounds where your team got the first kill and still lost. The comparison is the teams you played against, in rounds where they got the first kill.",
      tries: ["After the first kill, regroup before the next fight.", "On defense, stop peeking and make them use the clock.", "On attack, hit the site where the kill opened space, or hold and wait for a push."],
    },
    "lost-plant": {
      name: "Losing after planting", say: (r) => `Your team loses ${r} of rounds after planting`, chance: "round", chances: "rounds with a plant", team: true,
      how: "Counts attack rounds where your team planted the spike and still lost. The comparison is the teams you played against, in rounds where they planted.",
      tries: ["Plant for the spot your team will hold from.", "Keep one ability for the defuse sound.", "Spread out so one player can't clear everyone in a row."],
    },
    "lost-eco": {
      name: "Losing to a save", say: (r) => `Your team loses ${r} of full buys against a save`, chance: "round", chances: "full buys against a save", team: true,
      how: "Counts rounds where your team's gear was worth 20,000 credits or more, the other team's was under 10,000, and your team still lost. Pistol rounds and overtime are left out.",
      tries: ["Keep your distance, since cheap guns win up close.", "Clear corners in pairs so one rush can't take two rifles.", "Don't chase kills once you're ahead."],
    },
    "long-session": {
      name: "Playing four or more in a row", say: (r) => `From your fourth match in a row, ${r} of your rounds are quiet`, chance: "round", chances: "rounds from the fourth match on", self: "Your other matches",
      how: "Compares your quiet rounds (no kill, assist, survival or trade) from the fourth match of a session on with the same rate in your other matches. A break of an hour starts a new session.",
      tries: ["Stop after three matches and compare the next two weeks.", "Take a real break after the third match.", "Play the matches that matter to you first."],
    },
    "after-losses": {
      name: "Playing on after two losses", say: (r) => `After two losses in a row, ${r} of your rounds are quiet`, chance: "round", chances: "rounds played after two straight losses", self: "Your other matches",
      how: "Compares your quiet rounds (no kill, assist, survival or trade) in matches started within an hour of two or more straight losses with the same rate in your other matches.",
      tries: ["Take a 30-minute break after the second loss.", "Play a deathmatch or unrated before queueing again.", "Set a stop rule before the first match."],
    },
  };
  const textOf = (h) => TEXT[h.id] || {
    name: `Rounds lost on ${h.map}`, say: (r) => `You lose ${r} of your rounds on ${h.map}`, chance: "round", chances: `rounds on ${h.map}`, self: "Your other maps", team: true,
    how: `Counts every round you lost on ${h.map} and compares it with the rounds you lost on every other map.`,
    tries: ["Watch one lost match on this map and write down where each round broke.", "Pick one default for each side and repeat it for five matches.", "Try the agent you win most with here."],
  };
  const GROUPS = [["clear", "Clear habits"], ["possible", "Possible, needs more matches to be sure"], ["unsure", "Can't tell from these matches"], ["none", "No big gap"], ["strength", "Better than the comparison"], ["more", "Not enough matches yet"]];
  const ROLE = { Duelist: "duelists", Initiator: "initiators", Controller: "controllers", Sentinel: "sentinels" };

  const state = { who: "duelist", last: 0, map: "", agent: "", habit: null, picked: false, allGames: false };
  const cache = {};
  let result = null, live = false, asked = 0;

  function against(h) {
    const t = textOf(h);
    if (t.self) return t.self;
    if (h.vs === "team") return "Teams you played against";
    const roles = [...new Set(result.matches.map((m) => m.role).filter(Boolean))];
    return roles.length === 1 ? `Other ${ROLE[roles[0]]} in your matches` : "Players in the same role in your matches";
  }

  const extraText = (h) => (h.status === "clear" || h.status === "possible" ? `${num(Math.max(1, h.extra))} extra` : "");

  /* ---------- where the result comes from ---------- */
  const call = async (path, method = "GET") => {
    const res = await fetch(API + path, { method, credentials: "include" });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw Object.assign(new Error(body.error || "Something went wrong. Try again in a minute."), { status: res.status, wait: body.wait });
    return body;
  };
  async function load() {
    const filter = { last: state.last || null, map: state.map || null, agent: state.agent || null };
    if (live) {
      const q = new URLSearchParams(Object.entries(filter).filter(([, v]) => v));
      return call("/api/habits?" + q);
    }
    const p = state.who;
    cache[p] = cache[p] || S.generate(S.PROFILES[p]).map((m) => E.digest(m, S.ME, S.content));
    return E.judge(cache[p], filter);
  }
  async function run() {
    const mine = ++asked;
    let next;
    try { next = await load(); } catch (e) { if (mine === asked) failed(e); return; }
    if (mine !== asked) return; // a newer choice is already loading
    result = next;
    if (!state.picked || !result.habits.some((h) => h.id === state.habit)) state.habit = result.habits[0].id;
    choices("map", "All maps", result.maps);
    choices("agent", "All agents", result.agents);
    drawList();
    drawDetail();
  }
  function choices(id, all, values) {
    $(id).innerHTML = `<option value="">${all}</option>` + values.map((v) => `<option>${esc(v)}</option>`).join("");
    if (state[id] && !values.includes(state[id])) state[id] = "";
    $(id).value = state[id];
  }

  function drawList() {
    const { matches, habits } = result;
    const w = matches.filter((m) => m.result === "win").length, l = matches.filter((m) => m.result === "loss").length;
    const clear = habits.filter((h) => h.status === "clear").length;
    const verdict = habits.every((h) => h.status === "more") ? "Too few matches to judge any habit." : clear ? `${many(clear, "clear habit")}.` : "No clear habit found.";
    $("summary").innerHTML = `<strong>${verdict}</strong> ${many(matches.length, "match", "matches")}: ${w} won, ${l} lost.`;
    $("results").hidden = !matches.length;
    if (!matches.length) return;
    $("list").innerHTML = GROUPS.map(([status, title]) => {
      const rows = habits.filter((h) => h.status === status);
      if (!rows.length) return "";
      const items = rows.map((h) => {
        const has = h.rate != null && h.baseRate != null;
        return `<button type="button" class="${status}" data-habit="${esc(h.id)}" aria-current="${h.id === state.habit}">
          <b>${esc(textOf(h).name)}</b><span class="extra">${extraText(h)}</span>
          ${status === "more" ? `<span class="rate">${h.n ? `${h.x} of ${h.n} ${esc(textOf(h).chances)}` : "None yet"}</span>` : has ? `<span class="bar"><i style="width:${h.rate * 100}%"></i><u style="left:${h.baseRate * 100}%"></u></span><span class="rate">${pc(h.rate)} vs ${pc(h.baseRate)}</span>` : ""}
        </button>`;
      }).join("");
      /* On a phone, the groups that need no action start folded so the finding stays close to the top */
      const main = status === "clear" || status === "possible" || rows.length === habits.length;
      const open = main || !matchMedia("(max-width: 860px)").matches || rows.some((h) => h.id === state.habit);
      return main ? `<h2>${title}</h2>${items}` : `<details${open ? " open" : ""}><summary>${title} (${rows.length})</summary>${items}</details>`;
    }).join("");
  }

  function drawDetail() {
    const h = result.habits.find((x) => x.id === state.habit), t = textOf(h), ms = result.matches;
    const when = (e) => (e.t == null ? "" : clock(e.t));
    const at = new Map(h.evidence.map((e) => [e.match + "|" + e.round, e])), per = new Map(h.perMatch.map(([i, x, n]) => [i, [x, n]]));
    const judged = h.status !== "more";
    const extra = h.extra ?? 0;
    const figures = judged ? [
      [num(h.x), `of ${num(h.n)} ${t.chances}`],
      [`${num(Math.abs(extra))} ${extra >= 0 ? "more" : "fewer"}`, `than expected. Likely range: ${span(h)}`],
      h.isLoss ? [num(h.matches), h.map ? `matches on ${h.map}` : "matches"] : h.wins ? [pc(h.wins.hit), `of rounds won when this happened${t.self ? "" : " to someone in your matches"}, ${pc(h.wins.miss)} when it didn't`] : [num(h.matches), "matches"],
    ] : [[num(h.x), `of ${num(h.n)} ${t.chances}`], [num(h.matches), `matches with a chance to judge it. It takes at least ${h.needs}`]];

    /* change over time: blocks of five matches, oldest first; the newest block may be short */
    const blocks = [];
    for (let i = 0; i < ms.length; i += 5) {
      let x = 0, n = 0;
      for (let k = i; k < Math.min(i + 5, ms.length); k++) { const v = per.get(k); if (v) { x += v[0]; n += v[1]; } }
      blocks.push({ x, n, from: ms[i].start, to: ms[Math.min(i + 4, ms.length - 1)].start });
    }
    const top = Math.max(0.05, h.baseRate || 0, ...blocks.map((b) => (b.n ? b.x / b.n : 0))) * 1.05;

    const lossOnly = !!h.isLoss;
    const recent = h.evidence.filter((e) => !e.won).slice(-8).reverse();
    $("detail").className = h.status;
    $("detail").innerHTML = `
      <h2>${esc(h.n ? t.say(pc(h.rate)) : t.name)}</h2>
      <p class="versus">${h.baseRate != null && h.n ? `${esc(against(h))}: <strong>${pc(h.baseRate)}</strong>.` : ""} ${{ clear: "This gap is unlikely to be luck.", possible: "This could still be luck.", unsure: "The gap is too uncertain to call either way.", none: "Any gap against you is likely small.", strength: "This is clearly better than the comparison.", more: "Too early to call this a habit." }[h.status]}</p>
      <div class="figures">${figures.map(([v, l]) => `<div><strong>${v}</strong><span>${esc(l)}</span></div>`).join("")}</div>
      <h3>Every round it happened</h3>
      <div class="key"><span style="--c:var(--red)">${lossOnly ? "Round lost this way" : "Happened, round lost"}</span>${lossOnly ? "" : `<span style="--c:var(--blue)">Happened, round won</span>`}<span style="--c:var(--cell)">Other rounds</span></div>
      <div id="games"></div>
      ${sides(h)}
      <div class="pair">
        <div><h3>Every five matches</h3>${trend(blocks, top, h)}${change(h)}</div>
        <div><h3>Things to try</h3>${goal(h, t)}<ul>${t.tries.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
      </div>
      <div class="rewatch"><h3>Latest lost rounds to rewatch</h3>${recent.length ? `<table><thead><tr><th>Match</th><th>Agent</th><th>Round</th>${recent.some((e) => e.t != null) ? "<th>Round time</th>" : ""}</tr></thead><tbody>${recent.map((e) => { const m = ms[e.match]; return `<tr><td>${day(m.start)}, ${esc(m.map)} ${m.us}–${m.them}</td><td>${esc(m.agent)}</td><td>${e.round}${detailOf(h, e)}</td>${recent.some((q) => q.t != null) ? `<td>${when(e)}</td>` : ""}</tr>`; }).join("")}</tbody></table>` : "<p>None in these matches.</p>"}</div>
      <details><summary>How this is measured</summary>
        <p>${esc(t.how)}</p>
        <p>"Clear" means a gap this large would rarely come from luck. The check counts whole matches, not single rounds, and allows for testing ${result.habits.filter((x) => x.enough).length} habits at once, so on average no more than 1 in 20 habits marked clear should be chance. The gap also has to be reliably larger than a small one. "Possible" falls short of that bar. With a filter on, the bar is higher, because every filter gives luck another chance. A habit found from few matches usually looks bigger than it is, so watch whether it stays.</p>
        <p>${lossOnly ? "" : "The win rates show what goes along with this, not what it caused. A round that is already going badly makes it likelier too. "}Agents in the same role play differently, so a gap can come from your agent as well as from you.</p>
        <p>The likely range covers 90% of the uncertainty.${t.team ? " This is a team result, so it isn't all down to you." : ""}</p>
      </details>`;
    drawGames(at, t);
  }

  function span(h) {
    const f = (v) => `${num(Math.abs(v))} ${v >= 0 ? "more" : "fewer"}`;
    return h.low >= 0 || h.high < 0 ? `${num(Math.min(Math.abs(h.low), Math.abs(h.high)))} to ${num(Math.max(Math.abs(h.low), Math.abs(h.high)))}` : `${f(h.low)} to ${f(h.high)}`;
  }

  function trend(blocks, top, h) {
    if (blocks.length < 2) return "<p>Shows up after six matches.</p>";
    const name = (b) => (b.from === b.to ? day(b.from) : `${day(b.from)} to ${day(b.to)}`);
    return `<div class="blocks">${h.baseRate != null ? `<hr style="bottom:${(h.baseRate / top) * 84}%">` : ""}${blocks.map((b) => `<div data-tip="${esc(`${name(b)}: ${b.n ? `${b.x} of ${b.n}` : "no chances"}`)}">${b.n ? pc(b.x / b.n) : "–"}<i style="height:${b.n ? (b.x / b.n / top) * 84 : 0}%"></i></div>`).join("")}</div>
      <div class="ends"><span>${day(blocks[0].from)}</span><span>${h.baseRate != null ? `Dashed line: comparison, ${pc(h.baseRate)}` : ""}</span><span>${day(blocks[blocks.length - 1].to)}</span></div>`;
  }

  function detailOf(h, e) {
    if (h.id === "off-buy") return e.extra === "saved" ? " (you saved, team bought)" : " (you bought, team saved)";
    return h.id === "alone" ? ` (${e.extra} m away)` : "";
  }

  function sides(h) {
    if (!h.sides || h.status === "more") return "";
    return `<div class="sides"><h3>By side</h3>${Object.entries(h.sides).map(([side, s]) => `<div data-tip="${esc(`${side}: ${s.x} of ${s.n}${s.baseRate == null ? "" : `. Comparison: ${pc(s.baseRate)}`}`)}"><span>${side}</span><span class="bar"><i style="width:${s.rate * 100}%"></i>${s.baseRate == null ? "" : `<u style="left:${s.baseRate * 100}%"></u>`}</span><span>${pc(s.rate)}${s.baseRate == null ? "" : ` vs ${pc(s.baseRate)}`}</span></div>`).join("")}</div>`;
  }

  function change(h) {
    const p = h.progress;
    if (!p) return "";
    const move = `${pc(p.before)} before, ${pc(p.now)} in your last 10 matches.`;
    return `<p class="change">${{ better: `<strong>Getting better.</strong> ${move}`, worse: `<strong>Getting worse.</strong> ${move}`, same: `No clear change. ${move}` }[p.change]}</p>`;
  }

  /* What the comparison rate would mean over the next 10 matches, at this player's own pace */
  function goal(h, t) {
    if ((h.status !== "clear" && h.status !== "possible") || h.isLoss || h.vs !== "role") return "";
    const per10 = (10 * h.n) / h.matches;
    return `<p class="goal">You average ${num(h.rate * per10)} in 10 matches. The comparison rate would be ${num(h.baseRate * per10)}.</p>`;
  }

  function drawGames(at) {
    const h = result.habits.find((x) => x.id === state.habit), ms = result.matches.filter((m) => !h.map || m.map === h.map), n = Math.max(24, ...ms.map((m) => m.rounds.length ? m.rounds[m.rounds.length - 1][0] : 0));
    const shown = ms.slice(state.allGames ? 0 : -16).reverse();
    const cells = (m) => Array.from({ length: n }, (_, k) => {
      const found = m.rounds.find((x) => x[0] === k + 1);
      if (!found) return `<b></b>`;
      const r = { n: found[0], won: found[1], side: found[2] === "?" ? null : found[2] };
      const e = at.get(m.index + "|" + r.n);
      const text = `${m.map}, round ${r.n}${r.side ? `, ${r.side.toLowerCase()}` : ""}: ${r.won ? "won" : "lost"}${e ? `. Happened${e.t != null ? ` at ${clock(e.t)}` : ""}` : ""}`;
      return `<i class="${e ? (e.won ? "w" : "l") : ""}" data-tip="${esc(text)}"></i>`;
    }).join("");
    $("games").innerHTML = `<div class="game nums" aria-hidden="true"><span></span><div class="cells" style="--n:${n}">${Array.from({ length: n }, (_, k) => `<b>${[1, 13, 25].includes(k + 1) ? k + 1 : ""}</b>`).join("")}</div></div>` +
      shown.map((m) => `<div class="game"><span><span>${esc(m.map)}</span><span>${m.us}–${m.them}</span></span><div class="cells" style="--n:${n}">${cells(m)}</div></div>`).join("") +
      (ms.length > 16 ? `<button type="button" class="showall" id="toggle">${state.allGames ? "Show the latest 16" : `Show all ${ms.length} matches`}</button>` : "");
  }

  /* ---------- signing in ---------- */
  const SAMPLE = $("intro").textContent;
  const say = (text) => { $("message").textContent = text; $("message").hidden = !text; };
  /* Back to made-up matches, and say so */
  function toSample(text) {
    live = false; asked++;
    $("account").hidden = $("confirm").hidden = true; $("signin").hidden = $("who-label").hidden = false;
    $("intro").textContent = SAMPLE;
    Object.assign(state, { picked: false, map: "", agent: "" });
    run();
    say(text);
  }
  function failed(e) {
    if (live && e.status === 401) { toSample("You've been signed out. Sign in again to see your matches."); return; }
    say(e.message);
  }

  /* The server reads a few matches per call, so this repeats until none are left. */
  async function fetchMatches() {
    for (let tries = 0; live && tries < 40; tries++) {
      let r;
      try { r = await call("/api/refresh", "POST"); } catch (e) {
        if (e.wait && tries < 39) { say(`${e.message} Trying again in ${e.wait} seconds.`); await new Promise((ok) => setTimeout(ok, e.wait * 1000)); continue; }
        failed(e); return;
      }
      if (r.added || tries === 0) await run();
      say(r.left ? `Reading your ranked matches: ${r.have} of ${r.have + r.left}.` : result && !result.totalMatches ? "Riot shows no ranked matches for this account yet." : "");
      if (!r.left) return;
    }
  }

  async function start() {
    $("who").innerHTML = Object.entries(S.PROFILES).map(([k, p]) => `<option value="${k}">${esc(p.label)}</option>`).join("");
    $("last").innerHTML = [[0, "All"], [30, "Last 30"], [20, "Last 20"]].map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
    if (location.hash === "#sign-in-failed") say("Riot sign-in didn't finish. Nothing was saved. Try again.");
    let me = null;
    if (API) try { me = await call("/api/me"); } catch { /* the sample still works without the server */ }
    if (me && me.open) {
      $("signin-link").hidden = false; $("signin-link").href = API + "/auth/riot";
      $("signin-off").hidden = true;
    }
    if (me && me.name) {
      live = true;
      $("intro").textContent = `Your ranked matches, ${me.name}.`;
      $("account").hidden = false; $("signin").hidden = true; $("who-label").hidden = true; $("results").hidden = true;
      say("Reading your ranked matches.");
      await fetchMatches();
      return;
    }
    await run();
  }

  $("signout").addEventListener("click", async () => { try { await call("/api/signout", "POST"); location.reload(); } catch (e) { failed(e); } });
  $("delete").addEventListener("click", () => { $("confirm").hidden = false; $("delete-yes").focus(); });
  $("delete-no").addEventListener("click", () => { $("confirm").hidden = true; $("delete").focus(); });
  $("delete-yes").addEventListener("click", async () => {
    try { await call("/api/delete", "POST"); } catch (e) { failed(e); return; }
    toSample("Your data is deleted. The page is back to sample matches.");
  });

  for (const id of ["who", "last", "map", "agent"]) $(id).addEventListener("change", () => {
    state[id] = id === "last" ? +$(id).value : $(id).value;
    if (id === "who") Object.assign(state, { picked: false, map: "", agent: "" });
    run();
  });
  $("controls").addEventListener("submit", (e) => e.preventDefault());
  $("list").addEventListener("click", (e) => {
    const b = e.target.closest("[data-habit]");
    if (!b) return;
    state.habit = b.dataset.habit; state.picked = true;
    for (const x of $("list").querySelectorAll("[data-habit]")) x.setAttribute("aria-current", x === b);
    drawDetail();
    if (matchMedia("(max-width: 860px)").matches) $("detail").scrollIntoView();
  });
  $("detail").addEventListener("click", (e) => { if (e.target.id === "toggle") { state.allGames = !state.allGames; drawDetail(); } });
  const tip = $("tip"), showTip = (e) => {
    const el = e.target.closest && e.target.closest("[data-tip]");
    tip.hidden = !el;
    if (!el) return;
    tip.textContent = el.dataset.tip;
    tip.style.left = Math.max(8, Math.min(e.clientX + 12, innerWidth - tip.offsetWidth - 8)) + "px";
    tip.style.top = Math.max(8, e.clientY - tip.offsetHeight - 12) + "px";
  };
  addEventListener("pointermove", showTip);
  addEventListener("pointerdown", showTip);
  addEventListener("scroll", () => { tip.hidden = true; }, { passive: true });

  start();
}
