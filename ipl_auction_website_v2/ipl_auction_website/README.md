# TATA IPL Live Mega Auction Arena (Auto-Flow Edition)

A real-time, responsive multiplayer IPL Auction web application built with **Python (Flask + Flask-SocketIO)**, **HTML5**, **CSS3**, and **JavaScript**.

## What's New in This Version
- **8-Second Auto Timer:** Every player starts with an **8-second countdown**.
- **+4 Seconds on Every Bid:** Raising the paddle adds **+4 seconds** immediately so bidding wars flow naturally without manual resets.
- **Automatic Progression:** When the timer hits `0`, the player is automatically hammered **Sold** or **Unsold**, and after a 3-second reveal the server **automatically brings up the next player**.
- **Full Host Manual Override:** The Auctioneer can toggle **Auto: ON / OFF**, **Start / Resume**, **Pause**, **Hammer (Sold/Unsold)**, **Next Player**, **Re-Auction Unsold**, or **Reset** at any time.
- **Ready for Cloud Hosting:** `requirements.txt` includes `gunicorn==22.0.0`.

## Run Locally
```bash
pip install -r requirements.txt
python app.py
```
Open `http://127.0.0.1:5000` (or `http://<YOUR-IP>:5000` on the same Wi-Fi).
