const socket = io();

let myTeamId = null;
let myName = null;
let isHost = false;
let selectedTeamOnLogin = null;
let latestState = null;
let poolFilter = "all";

function playTone(freq = 620, duration = 0.08, type = "triangle") {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.value = freq;
    gain.gain.value = 0.12;
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + duration);
    osc.stop(ctx.currentTime + duration);
  } catch (e) {}
}

socket.on("state_update", (s) => {
  latestState = s;
  renderLoginTeams(s.teams);
  renderTeamsSidebar(s.teams);
  renderStage(s);
  renderLogs(s.logs);
  renderPool(s.players_summary);
  document.getElementById("round-info").textContent =
    `Round ${s.round} • ${s.stats.sold}/${s.stats.total} Sold`;
  document.getElementById("stats-pill").textContent = `${s.stats.pending} Pending`;

  const autoPill = document.getElementById("auto-status-pill");
  autoPill.textContent = s.auto_mode ? "AUTO: ON" : "AUTO: MANUAL";
  autoPill.className = "auto-pill " + (s.auto_mode ? "on" : "off");

  const autoBtn = document.getElementById("auto-toggle-btn");
  if (autoBtn) autoBtn.textContent = s.auto_mode ? "Auto: ON" : "Auto: OFF";
});

socket.on("timer_tick", (d) => {
  const ring = document.getElementById("timer-ring");
  document.getElementById("timer-val").textContent = d.timer;
  if (d.timer <= 3) {
    ring.classList.add("danger");
    playTone(880, 0.05, "sine");
  } else {
    ring.classList.remove("danger");
  }
});

socket.on("bid_placed", (d) => {
  playTone(720, 0.1, "triangle");
  document.getElementById("bid-error").textContent = "";
  const ring = document.getElementById("timer-ring");
  ring.classList.add("extended");
  ring.classList.remove("danger");
  if (typeof d.timer === "number") {
    document.getElementById("timer-val").textContent = d.timer;
  }
  setTimeout(() => ring.classList.remove("extended"), 450);
});

socket.on("player_result", (r) => {
  const b = document.getElementById("result-banner");
  b.className = "result-banner " + r.status;
  if (r.status === "sold") {
    b.textContent = `SOLD! ${r.player} → ${r.team} for ₹${Number(r.price).toFixed(2)} Cr`;
    playTone(523, 0.18, "triangle");
    setTimeout(() => playTone(659, 0.25, "triangle"), 120);
  } else {
    b.textContent = `UNSOLD: ${r.player}`;
    playTone(260, 0.25, "sawtooth");
  }
  setTimeout(() => b.classList.add("hidden"), 2800);
});

socket.on("joined_ok", (d) => {
  myName = d.name;
  myTeamId = d.team_id;
  isHost = d.is_host;
  document.getElementById("login-overlay").classList.add("hidden");
  document.getElementById("my-team-pill").textContent = `${myTeamId} • ${myName}`;
  if (isHost) document.getElementById("host-bar").classList.remove("hidden");
});

socket.on("error_msg", (d) => {
  const loginErr = document.getElementById("login-error");
  const bidErr = document.getElementById("bid-error");
  if (!document.getElementById("login-overlay").classList.contains("hidden")) {
    loginErr.textContent = d.msg;
  } else {
    bidErr.textContent = d.msg;
    setTimeout(() => { bidErr.textContent = ""; }, 3000);
  }
});

function renderLoginTeams(teams) {
  const grid = document.getElementById("team-select-grid");
  grid.innerHTML = "";
  Object.values(teams).forEach((t) => {
    const taken = t.owner_name && t.owner_sid !== null;
    const div = document.createElement("div");
    div.className = "team-opt" + (selectedTeamOnLogin === t.id ? " selected" : "") + (taken ? " taken" : "");
    div.style.borderTop = `4px solid ${t.color}`;
    div.innerHTML = `<div class="t-short">${t.short}</div><div class="t-owner">${taken ? t.owner_name : "Available"}</div>`;
    if (!taken) {
      div.onclick = () => {
        selectedTeamOnLogin = t.id;
        renderLoginTeams(teams);
        document.getElementById("join-btn").disabled = false;
      };
    }
    grid.appendChild(div);
  });
}

document.getElementById("join-btn").onclick = () => {
  const name = document.getElementById("owner-name").value.trim();
  const asHost = document.getElementById("as-host").checked;
  if (!name || !selectedTeamOnLogin) {
    document.getElementById("login-error").textContent = "Enter your name and pick a team.";
    return;
  }
  socket.emit("join_team", { name, team_id: selectedTeamOnLogin, as_host: asHost });
};

function renderTeamsSidebar(teams) {
  const list = document.getElementById("teams-list");
  list.innerHTML = "";
  Object.values(teams).forEach((t) => {
    const row = document.createElement("div");
    row.className = "team-row";
    row.style.borderLeftColor = t.color;
    row.onclick = () => openSquadModal(t);
    row.innerHTML = `
      <div class="team-row-top">
        <span>${t.short} ${t.id === myTeamId ? "⭐" : ""}</span>
        <span class="team-purse">₹${t.purse.toFixed(2)} Cr</span>
      </div>
      <div class="team-row-sub">
        <span>${t.owner_name || "No Owner"}</span>
        <span>${t.squad.length}/25 • OS ${t.overseas_count}/8</span>
      </div>
    `;
    list.appendChild(row);
  });
}

function renderStage(s) {
  const empty = document.getElementById("stage-empty");
  const active = document.getElementById("stage-active");
  document.getElementById("timer-val").textContent = s.timer;

  if (!s.current_player) {
    empty.classList.remove("hidden");
    active.classList.add("hidden");
    document.getElementById("player-set").textContent = s.auction_started ? "ROUND COMPLETE" : "WAITING TO START";
    return;
  }
  empty.classList.add("hidden");
  active.classList.remove("hidden");

  const p = s.current_player;
  const initials = p.name.split(" ").map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  document.getElementById("player-avatar").textContent = initials;
  document.getElementById("player-set").textContent = `${p.set_name} SET • #${p.id}`;
  document.getElementById("player-name").textContent = p.name;
  document.getElementById("player-country").textContent = p.country + (p.is_overseas ? " (OS)" : "");
  document.getElementById("player-role").textContent = p.role;
  document.getElementById("player-cap").textContent = p.capped ? "Capped" : "Uncapped";
  document.getElementById("base-price").textContent = `₹${p.base_price.toFixed(2)} Cr`;
  document.getElementById("current-bid").textContent = `₹${s.current_bid.toFixed(2)} Cr`;
  document.getElementById("current-bidder").textContent = s.current_bidder || "No Bids";
  document.getElementById("next-bid-label").textContent = `₹${s.next_bid.toFixed(2)} Cr`;

  const bidBtn = document.getElementById("bid-btn");
  bidBtn.disabled = !s.timer_running || s.auction_paused || s.current_bidder === myTeamId || !myTeamId;
}

document.getElementById("bid-btn").onclick = () => {
  socket.emit("place_bid");
};

function hostAction(action) {
  if (action === "reset" && !confirm("Reset the entire auction? All teams return to 0 players & ₹130 Cr.")) return;
  socket.emit("host_action", { action });
}

function renderLogs(logs) {
  const el = document.getElementById("activity-log");
  el.innerHTML = logs.map((l) => `
    <div class="log-item ${l.kind}">
      <span class="log-time">${l.time}</span>
      <span>${l.msg}</span>
    </div>
  `).join("");
}

function renderPool(players) {
  const q = document.getElementById("pool-search").value.toLowerCase();
  const list = document.getElementById("pool-list");
  const filtered = players.filter((p) => {
    const matchF = poolFilter === "all" || p.status === poolFilter;
    const matchQ = p.name.toLowerCase().includes(q) || p.role.toLowerCase().includes(q) || p.country.toLowerCase().includes(q);
    return matchF && matchQ;
  });
  list.innerHTML = filtered.map((p) => `
    <div class="pool-item">
      <div>
        <div class="p-name">${p.name} ${p.is_overseas ? "✈" : ""}</div>
        <div class="p-sub">${p.role} • Base ₹${p.base_price.toFixed(2)} Cr</div>
      </div>
      <span class="pool-badge ${p.status}">${p.status === "sold" ? p.sold_to + " ₹" + p.sold_price.toFixed(2) : p.status.toUpperCase()}</span>
    </div>
  `).join("");
}

document.getElementById("pool-search").oninput = () => latestState && renderPool(latestState.players_summary);
document.querySelectorAll(".filter-btn").forEach((btn) => {
  btn.onclick = () => {
    document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    poolFilter = btn.dataset.filter;
    if (latestState) renderPool(latestState.players_summary);
  };
});

function openSquadModal(t) {
  document.getElementById("squad-modal-title").textContent = `${t.name} (${t.short})`;
  document.getElementById("squad-modal-stats").textContent =
    `Purse Left: ₹${t.purse.toFixed(2)} Cr  •  Squad: ${t.squad.length}/25  •  Overseas: ${t.overseas_count}/8`;
  const list = document.getElementById("squad-modal-list");
  if (!t.squad.length) {
    list.innerHTML = `<div style="color:#94a3b8;padding:12px;">No players bought yet.</div>`;
  } else {
    list.innerHTML = t.squad.map((p) => `
      <div class="squad-row">
        <span><strong>${p.name}</strong> (${p.role}${p.is_overseas ? " • OS" : ""})</span>
        <span style="color:#f5c542;font-weight:700;">₹${p.sold_price.toFixed(2)} Cr</span>
      </div>
    `).join("");
  }
  document.getElementById("squad-modal").classList.remove("hidden");
}

function closeSquadModal(e) {
  if (e.target.id === "squad-modal") e.target.classList.add("hidden");
}
