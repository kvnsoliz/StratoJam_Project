# ============================================================
# StratoJam — Flask UI Server
# Run: python app.py
# Then open: http://localhost:5000
# ============================================================

from flask import Flask, jsonify, request, send_from_directory
import os, sys

# Re-use all logic from atmospherE.py
from atmospherE import (
    fetch_weather, parse_weather, classify_weather,
    init_spotify, search_tracks,
    USE_OLLAMA
)

app = Flask(__name__, static_folder=".", static_url_path="")

# Cache Spotify client so we don't re-auth on every request
_sp = None

def get_spotify():
    global _sp
    if _sp is None:
        _sp = init_spotify()
    return _sp


@app.route("/")
def index():
    return send_from_directory(".", "ui.html")


@app.route("/api/jam", methods=["POST"])
def jam():
    data      = request.get_json()
    location  = (data.get("location") or "").strip()
    num       = int(data.get("num_tracks", 10))
    use_ai    = data.get("use_ollama", USE_OLLAMA)

    if not location:
        return jsonify({"error": "Please enter a location."}), 400

    try:
        raw     = fetch_weather(location)
        weather = parse_weather(raw)
        signals = classify_weather(weather, use_ollama=use_ai)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    try:
        sp     = get_spotify()
        tracks = search_tracks(sp, signals["queries"], total=num)
    except Exception as e:
        return jsonify({"error": f"Spotify error: {e}"}), 500

    # Serialize tracks to only what the UI needs
    track_list = []
    for t in tracks:
        artists = t.get("artists", [])
        album   = t.get("album", {})
        track_list.append({
            "name":       t.get("name", "Unknown"),
            "artist":     artists[0].get("name", "Unknown") if artists else "Unknown",
            "album":      album.get("name", "Unknown"),
            "url":        t.get("external_urls", {}).get("spotify", "#"),
            "popularity": t.get("popularity", 0),
            "duration_ms": t.get("duration_ms", 0),
            "image":      (album.get("images") or [{}])[0].get("url", ""),
            "preview_url": t.get("preview_url") or "",
        })

    return jsonify({
        "weather": weather,
        "mood":    signals["mood"],
        "queries": signals["queries"],
        "tracks":  track_list,
    })


if __name__ == "__main__":
    print("\n  🎵  StratoJam starting...")
    print("  Open http://localhost:5000 in your browser\n")
    app.run(debug=False, port=5000)