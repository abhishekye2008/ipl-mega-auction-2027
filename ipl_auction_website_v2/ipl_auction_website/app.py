"""
IPL Live Mega Auction Server (Auto-Flow Edition)
- Starts with 8-second timer per player
- Extends timer by +4 seconds whenever a new bid is placed
- Automatically hammers Sold/Unsold when timer hits 0, then auto-advances to next player after a brief 3s reveal
- Host (Auctioneer) can manually override at any time: Start/Resume, Pause, Toggle Auto-Next, Hammer Sold/Unsold, Next Player, Re-Auction Unsold, Reset
"""

import copy
import time
import threading
import csv
import io
from flask import Flask, render_template, request, Response
from flask_socketio import SocketIO, emit
from players_data import TEAMS, PLAYERS

app = Flask(__name__)
app.config["SECRET_KEY"] = "ipl-auction-secret-2026-live"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

# Standard IPL Auction Constants
INITIAL_PURSE = 130.00  # ₹130 Cr
MAX_SQUAD_SIZE = 25
MIN_SQUAD_SIZE = 18
MAX_OVERSEAS = 8

BID_TIMER_SECONDS = 8       # Initial countdown per player
BID_EXTEND_SECONDS = 4      # Added to timer on each new bid
AUTO_NEXT_DELAY = 3         # Seconds to display SOLD/UNSOLD before auto-advancing

lock = threading.Lock()

def create_initial_state():
    teams_state = {}
    for t in TEAMS:
        teams_state[t["id"]] = {
            "id": t["id"],
            "name": t["name"],
            "short": t["short"],
            "color": t["color"],
            "accent": t["accent"],
            "purse": INITIAL_PURSE,
            "owner_name": None,
            "owner_sid": None,
            "squad": [],
            "overseas_count": 0,
        }
    return {
        "teams": teams_state,
        "players": copy.deepcopy(PLAYERS),
        "current_index": -1,
        "current_bid": 0.0,
        "current_bidder": None,
        "timer": BID_TIMER_SECONDS,
        "timer_running": False,
        "auction_started": False,
        "auction_paused": False,
        "auto_mode": True,          # Auto-advance to next player automatically
        "next_player_countdown": 0, # >0 while showing SOLD/UNSOLD before next player
        "round": 1,
        "logs": [],
        "host_sid": None,
        "connected_users": {},
        "bid_history": [],
    }

state = create_initial_state()

def get_bid_increment(current_bid):
    if current_bid < 1.00:
        return 0.05
    elif current_bid < 2.00:
        return 0.10
    elif current_bid < 5.00:
        return 0.20
    else:
        return 0.25

def get_next_bid(current_bid, base_price, has_bidder):
    if not has_bidder:
        return round(base_price, 2)
    return round(current_bid + get_bid_increment(current_bid), 2)

def add_log(msg, kind="info"):
    ts = time.strftime("%H:%M:%S")
    state["logs"].insert(0, {"time": ts, "msg": msg, "kind": kind})
    if len(state["logs"]) > 60:
        state["logs"] = state["logs"][:60]

def get_public_state():
    current_player = None
    if 0 <= state["current_index"] < len(state["players"]):
        current_player = state["players"][state["current_index"]]
    next_bid = 0.0
    if current_player:
        next_bid = get_next_bid(
            state["current_bid"],
            current_player["base_price"],
            state["current_bidder"] is not None,
        )
    pending_count = sum(1 for p in state["players"] if p["status"] == "pending")
    sold_count = sum(1 for p in state["players"] if p["status"] == "sold")
    unsold_count = sum(1 for p in state["players"] if p["status"] == "unsold")

    return {
        "teams": state["teams"],
        "current_player": current_player,
        "current_bid": state["current_bid"],
        "current_bidder": state["current_bidder"],
        "next_bid": next_bid,
        "timer": state["timer"],
        "timer_running": state["timer_running"],
        "auction_started": state["auction_started"],
        "auction_paused": state["auction_paused"],
        "auto_mode": state["auto_mode"],
        "next_player_countdown": state["next_player_countdown"],
        "round": state["round"],
        "logs": state["logs"][:20],
        "bid_history": state["bid_history"][:10],
        "stats": {
            "total": len(state["players"]),
            "pending": pending_count,
            "sold": sold_count,
            "unsold": unsold_count,
        },
        "players_summary": [
            {
                "id": p["id"],
                "name": p["name"],
                "country": p["country"],
                "is_overseas": p["is_overseas"],
                "role": p["role"],
                "base_price": p["base_price"],
                "set_name": p["set_name"],
                "status": p["status"],
                "sold_to": p["sold_to"],
                "sold_price": p["sold_price"],
            }
            for p in state["players"]
        ],
        "rules": {
            "initial_purse": INITIAL_PURSE,
            "max_squad": MAX_SQUAD_SIZE,
            "min_squad": MIN_SQUAD_SIZE,
            "max_overseas": MAX_OVERSEAS,
            "bid_timer": BID_TIMER_SECONDS,
            "bid_extend": BID_EXTEND_SECONDS,
        },
    }

def broadcast_state():
    socketio.emit("state_update", get_public_state())

def finalize_current_player():
    if not (0 <= state["current_index"] < len(state["players"])):
        return
    p = state["players"][state["current_index"]]
    state["timer_running"] = False

    if state["current_bidder"] is not None:
        tid = state["current_bidder"]
        team = state["teams"][tid]
        price = round(state["current_bid"], 2)
        p["status"] = "sold"
        p["sold_to"] = tid
        p["sold_price"] = price
        team["purse"] = round(team["purse"] - price, 2)
        team["squad"].append(copy.deepcopy(p))
        if p["is_overseas"]:
            team["overseas_count"] += 1
        add_log(f"SOLD! {p['name']} → {team['short']} for ₹{price:.2f} Cr", "sold")
        socketio.emit("player_result", {"status": "sold", "player": p["name"], "team": tid, "team_name": team["name"], "price": price})
    else:
        p["status"] = "unsold"
        add_log(f"UNSOLD: {p['name']} (Base ₹{p['base_price']:.2f} Cr)", "unsold")
        socketio.emit("player_result", {"status": "unsold", "player": p["name"]})

    # If auto_mode is enabled, schedule automatic advance to next player
    if state["auto_mode"] and state["auction_started"]:
        state["next_player_countdown"] = AUTO_NEXT_DELAY
    else:
        state["next_player_countdown"] = 0

def move_to_next_player():
    state["next_player_countdown"] = 0
    pending_indices = [i for i, p in enumerate(state["players"]) if p["status"] == "pending"]
    if not pending_indices:
        state["current_index"] = -1
        state["timer_running"] = False
        state["auction_started"] = False
        add_log("All players in this round have been auctioned!", "info")
        return False
    idx = pending_indices[0]
    state["current_index"] = idx
    p = state["players"][idx]
    state["current_bid"] = p["base_price"]
    state["current_bidder"] = None
    state["timer"] = BID_TIMER_SECONDS
    state["timer_running"] = True
    state["bid_history"] = []
    add_log(f"ON THE BLOCK: {p['name']} ({p['role']}, {p['country']}) | Base: ₹{p['base_price']:.2f} Cr", "info")
    return True

def timer_loop():
    while True:
        time.sleep(1)
        with lock:
            if not state["auction_started"] or state["auction_paused"]:
                continue

            if state["timer_running"]:
                state["timer"] -= 1
                if state["timer"] <= 0:
                    state["timer"] = 0
                    finalize_current_player()
                    broadcast_state()
                else:
                    socketio.emit("timer_tick", {"timer": state["timer"]})
            elif state["auto_mode"] and state["next_player_countdown"] > 0:
                state["next_player_countdown"] -= 1
                if state["next_player_countdown"] <= 0:
                    move_to_next_player()
                    broadcast_state()

threading.Thread(target=timer_loop, daemon=True).start()

# ---------------- HTTP Routes ----------------
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/export/csv")
def export_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Player Name", "Country", "Overseas", "Role", "Set", "Base Price (Cr)", "Status", "Sold To", "Sold Price (Cr)"])
    for p in state["players"]:
        writer.writerow([
            p["id"], p["name"], p["country"], "Yes" if p["is_overseas"] else "No",
            p["role"], p["set_name"], f"{p['base_price']:.2f}", p["status"].upper(),
            p["sold_to"] or "-", f"{p['sold_price']:.2f}" if p["sold_price"] else "-"
        ])
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=ipl_auction_results.csv"},
    )

# ---------------- Socket.IO Events ----------------
@socketio.on("connect")
def on_connect():
    emit("state_update", get_public_state())

@socketio.on("disconnect")
def on_disconnect():
    sid = request.sid
    with lock:
        user = state["connected_users"].pop(sid, None)
        if user and user.get("team_id"):
            tid = user["team_id"]
            if state["teams"][tid]["owner_sid"] == sid:
                state["teams"][tid]["owner_sid"] = None
                add_log(f"{user['name']} ({tid}) disconnected.", "info")
        if state["host_sid"] == sid:
            state["host_sid"] = None
        broadcast_state()

@socketio.on("join_team")
def on_join_team(data):
    sid = request.sid
    name = (data.get("name") or "").strip()[:24]
    team_id = (data.get("team_id") or "").strip().upper()
    as_host = bool(data.get("as_host", False))

    if not name:
        emit("error_msg", {"msg": "Please enter your name."})
        return
    if team_id not in state["teams"]:
        emit("error_msg", {"msg": "Invalid IPL team selected."})
        return

    with lock:
        team = state["teams"][team_id]
        if team["owner_name"] and team["owner_name"].lower() != name.lower() and team["owner_sid"] is not None:
            emit("error_msg", {"msg": f"{team['name']} is already taken by {team['owner_name']}!"})
            return

        prev = state["connected_users"].get(sid)
        if prev and prev.get("team_id") and prev["team_id"] != team_id:
            old_t = state["teams"][prev["team_id"]]
            if old_t["owner_sid"] == sid:
                old_t["owner_name"] = None
                old_t["owner_sid"] = None

        team["owner_name"] = name
        team["owner_sid"] = sid

        is_host = as_host or (state["host_sid"] is None)
        if is_host:
            state["host_sid"] = sid

        state["connected_users"][sid] = {
            "name": name,
            "team_id": team_id,
            "is_host": is_host,
        }
        add_log(f"{name} joined as owner of {team['name']} ({team_id})", "info")
        emit("joined_ok", {"name": name, "team_id": team_id, "is_host": is_host})
        broadcast_state()

@socketio.on("place_bid")
def on_place_bid():
    sid = request.sid
    with lock:
        user = state["connected_users"].get(sid)
        if not user:
            emit("error_msg", {"msg": "You must select a team first."})
            return
        if not state["auction_started"] or state["auction_paused"] or not state["timer_running"]:
            emit("error_msg", {"msg": "Bidding is not active right now."})
            return
        if not (0 <= state["current_index"] < len(state["players"])):
            return

        tid = user["team_id"]
        team = state["teams"][tid]
        p = state["players"][state["current_index"]]

        if state["current_bidder"] == tid:
            emit("error_msg", {"msg": "You already hold the highest bid!"})
            return
        if len(team["squad"]) >= MAX_SQUAD_SIZE:
            emit("error_msg", {"msg": f"Squad full! Max {MAX_SQUAD_SIZE} players allowed."})
            return
        if p["is_overseas"] and team["overseas_count"] >= MAX_OVERSEAS:
            emit("error_msg", {"msg": f"Overseas limit reached! Max {MAX_OVERSEAS} overseas players."})
            return

        next_bid = get_next_bid(state["current_bid"], p["base_price"], state["current_bidder"] is not None)
        if team["purse"] < next_bid:
            emit("error_msg", {"msg": f"Insufficient purse! Need ₹{next_bid:.2f} Cr (Have ₹{team['purse']:.2f} Cr)."})
            return

        state["current_bid"] = next_bid
        state["current_bidder"] = tid
        # Extend timer by +4 seconds whenever a new bid is placed
        state["timer"] += BID_EXTEND_SECONDS
        ts = time.strftime("%H:%M:%S")
        state["bid_history"].insert(0, {"time": ts, "team": tid, "owner": user["name"], "amount": next_bid})
        add_log(f"BID: {tid} bids ₹{next_bid:.2f} Cr (+{BID_EXTEND_SECONDS}s) for {p['name']}", "bid")
        socketio.emit("bid_placed", {"team": tid, "amount": next_bid, "color": team["color"], "timer": state["timer"]})
        broadcast_state()

@socketio.on("host_action")
def on_host_action(data):
    action = data.get("action")
    with lock:
        if action == "start":
            state["auction_started"] = True
            state["auction_paused"] = False
            if state["current_index"] == -1:
                move_to_next_player()
            elif not state["timer_running"] and state["players"][state["current_index"]]["status"] != "pending":
                move_to_next_player()
            else:
                state["timer_running"] = True
        elif action == "pause":
            state["auction_paused"] = not state["auction_paused"]
            add_log("Auction PAUSED by Auctioneer." if state["auction_paused"] else "Auction RESUMED.", "info")
        elif action == "toggle_auto":
            state["auto_mode"] = not state["auto_mode"]
            if not state["auto_mode"]:
                state["next_player_countdown"] = 0
            add_log(f"Auto-Flow Mode turned {'ON' if state['auto_mode'] else 'OFF (Manual)'} by Auctioneer.", "info")
        elif action == "sold":
            if state["current_index"] >= 0 and state["players"][state["current_index"]]["status"] == "pending":
                finalize_current_player()
        elif action == "next":
            move_to_next_player()
        elif action == "reauction_unsold":
            count = 0
            for p in state["players"]:
                if p["status"] == "unsold":
                    p["status"] = "pending"
                    count += 1
            if count > 0:
                state["round"] += 1
                state["auction_started"] = True
                state["auction_paused"] = False
                add_log(f"Accelerated Round {state['round']}: {count} unsold players back in pool!", "info")
                move_to_next_player()
            else:
                emit("error_msg", {"msg": "No unsold players to re-auction."})
                return
        elif action == "reset":
            old_users = copy.deepcopy(state["connected_users"])
            old_host = state["host_sid"]
            new_s = create_initial_state()
            new_s["connected_users"] = old_users
            new_s["host_sid"] = old_host
            for sid, u in old_users.items():
                tid = u["team_id"]
                new_s["teams"][tid]["owner_name"] = u["name"]
                new_s["teams"][tid]["owner_sid"] = sid
            state.clear()
            state.update(new_s)
            add_log("Auction has been RESET to 0 players & full ₹130 Cr purse.", "info")
        broadcast_state()

if __name__ == "__main__":
    print("=" * 55)
    print("  IPL LIVE AUTO-AUCTION SERVER RUNNING")
    print("  Local:   http://127.0.0.1:5000")
    print("  Network: http://<YOUR-IP-ADDRESS>:5000")
    print("=" * 55)
    socketio.run(app, host="0.0.0.0", port=5000, debug=False)
