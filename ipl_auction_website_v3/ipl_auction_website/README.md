# TATA IPL Live Mega Auction Arena (Auto-Timer v3)

A real-time, responsive multiplayer IPL Auction web application built with **Python (Flask + Flask-SocketIO)**, **HTML5**, **CSS3**, and **JavaScript**.

## What Was Fixed in v3
- **Strict 8-Second Maximum Timer:** Every player starts at `8` seconds, and placing a new bid resets the timer to **`8` seconds max** (it can never go above 8s).
- **100% Automatic Transfer:** When the 8-second countdown hits `0` (no other team bids), the player is **automatically transferred** to the highest bidding team (or marked **Unsold** if no bids). After a 3-second reveal, the next player starts automatically.
- **No Hammer Button:** Removed completely from the Auctioneer bar since selling is fully automatic.

## Run Locally
```bash
pip install -r requirements.txt
python app.py
```
