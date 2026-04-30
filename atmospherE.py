# ============================================================
# ATMOSPHÈRE — Weather-Based Spotify Music Recommender
# VS Code / Local Python — Full Build
#
# Spotify deprecated endpoints removed:
#   ✗ /v1/recommendations  (killed Nov 2024)
#   ✗ /v1/audio-features   (killed Nov 2024)
# Only uses: /v1/search  +  /v1/tracks (still live)
#
# Ollama integration: generates extra search queries
# using a local LLM based on live weather data.
# ============================================================

import os
import json
import re
import random

import requests
import spotipy
from spotipy.oauth2 import SpotifyClientCredentials
from spotipy.oauth2 import SpotifyOAuth
from dotenv import load_dotenv

# ── Load .env ────────────────────────────────────────────────
load_dotenv()

# ── CONFIG ──────────────────────────────────────────────────
WEATHER_API_KEY       = os.getenv("WEATHER_API_KEY")
SPOTIFY_CLIENT_ID     = os.getenv("SPOTIFY_CLIENT_ID")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")

# ── OLLAMA (optional) ────────────────────────────────────────
# Set to True to use a local Ollama model for extra query ideas.
# Requires: `pip install ollama` and Ollama running locally.
# Pull a model first: `ollama pull llama3.2`
USE_OLLAMA   = True
OLLAMA_MODEL = "llama3.2:1b"   # change to "llama3.2", "mistral", "gemma3", etc. if preferred


# ════════════════════════════════════════════════════════════
# WEATHER
# ════════════════════════════════════════════════════════════

def fetch_weather(location: str) -> dict:
    url    = "https://api.weatherapi.com/v1/current.json"
    params = {"key": WEATHER_API_KEY, "q": location, "aqi": "no"}
    res    = requests.get(url, params=params)
    if res.status_code == 401:
        raise ValueError("Invalid WeatherAPI key — check your .env file.")
    if res.status_code == 400:
        raise ValueError(f"Location '{location}' not found.")
    if not res.ok:
        raise ValueError(f"WeatherAPI error {res.status_code}: {res.text}")
    return res.json()


def parse_weather(data: dict) -> dict:
    loc        = data["location"]
    current    = data["current"]
    local_time = loc["localtime"]
    hour       = int(local_time.split(" ")[1].split(":")[0])
    return {
        "city":          loc["name"],
        "country":       loc["country"],
        "local_time":    local_time,
        "hour":          hour,
        "is_day":        current["is_day"] == 1,
        "condition":     current["condition"]["text"],
        "code":          current["condition"]["code"],
        "temp_c":        round(current["temp_c"], 1),
        "feels_c":       round(current["feelslike_c"], 1),
        "humidity":      current["humidity"],
        "wind_kph":      round(current["wind_kph"], 1),
        "visibility_km": current["vis_km"],
        "cloud_pct":     current["cloud"],
        "precip_mm":     current["precip_mm"],
    }


# ════════════════════════════════════════════════════════════
# WEATHER → SEARCH SIGNALS
# ════════════════════════════════════════════════════════════

THUNDERSTORM_CODES  = {1087, 1273, 1276, 1279, 1282}
BLIZZARD_CODES      = {1114, 1117}
SNOW_CODES          = {1066, 1114, 1117, 1210, 1213, 1216, 1219,
                       1222, 1225, 1255, 1258}
SLEET_CODES         = {1069, 1072, 1168, 1171, 1198, 1201, 1204,
                       1207, 1249, 1252}
FOG_CODES           = {1030, 1135, 1147}
DRIZZLE_CODES       = {1063, 1072, 1150, 1153, 1168, 1171}
HEAVY_RAIN_CODES    = {1192, 1195, 1201, 1243, 1246}
RAIN_CODES          = {1180, 1183, 1186, 1189, 1192, 1195, 1198,
                       1201, 1240, 1243, 1246}
OVERCAST_CODES      = {1006, 1009}
PARTLY_CLOUDY_CODES = {1003}
CLEAR_CODES         = {1000}


def _base_signals(w: dict) -> tuple[str, list]:
    """Return (mood, queries) from hardcoded rules."""
    code   = w["code"]
    temp   = w["temp_c"]
    is_day = w["is_day"]

    if code in THUNDERSTORM_CODES:
        mood    = "stormy"
        queries = ["thunderstorm metal", "intense electronic storm",
                   "aggressive rock", "industrial dark", "heavy metal"]

    elif code in BLIZZARD_CODES:
        mood    = "blizzard"
        queries = ["blizzard ambient drone", "dark ambient winter",
                   "post-rock cold desolate", "minimal classical snow",
                   "icy atmospheric instrumental"]

    elif code in SNOW_CODES:
        mood    = "snowy"
        queries = ["peaceful snowfall piano", "cozy winter folk",
                   "soft classical winter", "acoustic winter morning",
                   "ambient snowfall"]

    elif code in SLEET_CODES:
        mood    = "sleety"
        queries = ["gloomy indie alternative", "moody alternative grey",
                   "post-rock melancholy", "atmospheric folk dark",
                   "shoegaze cold dreamy"]

    elif code in FOG_CODES:
        mood    = "foggy"
        queries = ["mysterious foggy ambient", "dream pop hazy morning",
                   "shoegaze ethereal mist", "trip hop foggy city",
                   "atmospheric post rock"]

    elif code in HEAVY_RAIN_CODES:
        mood    = "heavy rain"
        queries = ["heavy rain blues rock", "stormy soul music",
                   "grunge rainstorm dark", "powerful jazz rain",
                   "alternative rock pouring rain"]

    elif code in DRIZZLE_CODES:
        mood    = "drizzly"
        queries = ["light rain jazz cafe", "bossa nova drizzle",
                   "soft indie acoustic rain", "rainy day soul",
                   "mellow lo-fi rain"]

    elif code in RAIN_CODES:
        mood    = "rainy"
        queries = ["rainy day jazz classics", "melancholy indie rain",
                   "blues rainy night", "soul music rain",
                   "lo-fi chill rainy day"]

    elif code in OVERCAST_CODES:
        mood    = "overcast"
        queries = ["overcast indie alternative", "cloudy day folk",
                   "grey sky post rock", "mellow grunge overcast",
                   "introspective singer songwriter"]

    elif code in PARTLY_CLOUDY_CODES:
        mood    = "partly cloudy"
        queries = ["chill indie pop afternoon", "feel good acoustic folk",
                   "relaxed pop", "mellow singer songwriter",
                   "easy listening chill"]

    elif code in CLEAR_CODES:
        if not is_day:
            mood    = "clear night"
            queries = ["underground rap", "chill indie pop like The Marias",
                       "2010s throwback mix", "90s mix",
                       "soft pop hits"]
        else:
            mood    = "sunny"
            queries = ["dominican music", "kaysubis",
                       "bad bunny", "dubstep",
                       "energetic pop morning"]
    else:
        mood    = "mild"
        queries = ["chill indie pop", "relaxed acoustic folk",
                   "easy listening mellow", "soft pop pleasant",
                   "feel good chill"]

    # Temperature modifier
    if temp <= 0:
        queries.append("freezing cold ambient")
    elif temp <= 10:
        queries.append("cold day mix")
    elif temp >= 35:
        queries.append("scorching summer heat")
    elif temp >= 25:
        queries.append("hot summer upbeat")

    return mood, queries


def get_ollama_queries(w: dict, mood: str, n: int = 6) -> list:
    try:
        import ollama as _ollama
    except ImportError:
        print("  ⚠  ollama package not installed.")
        return []

    # Ask for one query per line — 1b models handle this far more reliably than JSON
    prompt = f"""Give me {n} Spotify search queries for this weather: {w['condition']}, {w['temp_c']}C, {'daytime' if w['is_day'] else 'nighttime'}, mood: {mood}.

One query per line. 2-5 words each. No numbers, no bullets, no explanation. Just the queries.
Session: {int(__import__('time').time())}"""

    for attempt in range(3):
        try:
            response = _ollama.chat(
                model   = OLLAMA_MODEL,
                messages= [{"role": "user", "content": prompt}],
                options = {"temperature": 0.8},
            )
            text = response["message"]["content"].strip()
            # Strip any intro sentence — real query lists are preceded by a blank line
            if '\n\n' in text:
                text = text.split('\n\n', 1)[1]

            # Parse lines — strip any bullets/numbers/quotes the model adds anyway
            lines = []
            for line in text.splitlines():
                clean = line.strip()
                clean = re.sub(r'^[\d\.\-\*\•]\s*', '', clean)  # remove leading bullets
                clean = clean.strip('"\'')                        # remove quotes
                clean = clean.split('#')[0].strip()               # remove inline comments
                skip_phrases = ['here are', 'based on', 'search quer', 'following', 
                                'for the weather', 'you described', 'spotify']
                if any(p in clean.lower() for p in skip_phrases):
                    continue
                # Skip if it reads like a sentence (too many words)
                if len(clean.split()) > 7:
                    continue

                if 4 < len(clean) < 80:
                    lines.append(clean)

            if len(lines) >= 2:
                return lines[:n]

            print(f"  ↺  Not enough lines (attempt {attempt + 1}/3), retrying...")

        except Exception as e:
            print(f"  ⚠  Ollama error (attempt {attempt + 1}/3): {type(e).__name__}: {e}")

    return []

def classify_weather(w: dict, use_ollama: bool = False) -> dict:
    mood, queries = _base_signals(w)

    if use_ollama:
        print("  🤖  Asking Ollama for music suggestions...")
        ollama_queries = get_ollama_queries(w, mood, n=6)
        if ollama_queries:
            # Blend: keep 2 hardcoded anchors + all Ollama suggestions
            queries = queries[:2] + ollama_queries
            print(f"  ✓  Ollama added {len(ollama_queries)} custom queries")
        else:
            print("  ↩  Falling back to built-in queries")

    return {"mood": mood, "queries": queries}


# ════════════════════════════════════════════════════════════
# SPOTIFY
# ════════════════════════════════════════════════════════════

def init_spotify() -> spotipy.Spotify:
    auth_manager = SpotifyClientCredentials(
        client_id     = SPOTIFY_CLIENT_ID,
        client_secret = SPOTIFY_CLIENT_SECRET,
    )
    return spotipy.Spotify(auth_manager=auth_manager)



def search_tracks(sp: spotipy.Spotify, queries: list, total: int = 10) -> list:
    seen   = set()
    tracks = []
    per_q  = max(5, total // len(queries) + 3)

    for query in queries:
        try:
            # Randomly offset — 0 = top results, higher = deeper cuts
            offset  = random.choice([0, 0, 10, 20, 30, 50])
            results = sp.search(q=query, type="track", limit=per_q, offset=offset)
            items   = results.get("tracks", {}).get("items", [])
            for item in items:
                tid = item.get("id")
                if tid and tid not in seen:
                    seen.add(tid)
                    tracks.append(item)
        except Exception as e:
            print(f"  Search failed ('{query}'): {e}")
            continue

        if len(tracks) >= total * 2:
            break

    random.shuffle(tracks)
    return tracks[:total]


# ════════════════════════════════════════════════════════════
# DISPLAY
# ════════════════════════════════════════════════════════════

def weather_emoji(condition: str) -> str:
    c = condition.lower()
    if any(w in c for w in ["thunder", "storm"]): return "⛈️"
    if "blizzard" in c:                           return "🌨️"
    if any(w in c for w in ["snow", "sleet"]):    return "❄️"
    if any(w in c for w in ["fog", "mist"]):      return "🌫️"
    if "heavy rain" in c:                         return "🌧️"
    if any(w in c for w in ["rain", "drizzle"]):  return "🌦️"
    if "overcast" in c:                           return "☁️"
    if "cloud" in c:                              return "⛅"
    if any(w in c for w in ["clear", "sunny"]):   return "☀️"
    return "🌡️"


def print_weather(w: dict, signals: dict):
    emoji = weather_emoji(w["condition"])
    print("\n" + "═" * 62)
    print(f"  {emoji}  {w['city']}, {w['country']}")
    print(f"       {w['local_time']}  ({'Day' if w['is_day'] else 'Night'})")
    print("═" * 62)
    print(f"  Condition   : {w['condition']}  (code {w['code']})")
    print(f"  Temperature : {w['temp_c']}°C  (feels like {w['feels_c']}°C)")
    print(f"  Humidity    : {w['humidity']}%")
    print(f"  Wind        : {w['wind_kph']} km/h")
    print(f"  Cloud cover : {w['cloud_pct']}%")
    print(f"  Visibility  : {w['visibility_km']} km")
    print(f"  Precip.     : {w['precip_mm']} mm")
    print("─" * 62)
    print(f"  Mood        : {signals['mood'].upper()}")
    print(f"  Queries     : {' · '.join(signals['queries'][:3])} ...")
    print("═" * 62)


def print_playlist(tracks: list):
    print(f"\n  🎵  YOUR WEATHER PLAYLIST  ({len(tracks)} tracks)")
    print("─" * 62)
    for i, track in enumerate(tracks, 1):
        name         = track.get("name", "Unknown")
        artists      = track.get("artists", [{}])
        artist       = artists[0].get("name", "Unknown") if artists else "Unknown"
        album        = track.get("album", {}).get("name", "Unknown")
        url          = track.get("external_urls", {}).get("spotify", "N/A")
        pop          = track.get("popularity", "—")
        duration_ms  = track.get("duration_ms", 0)
        mins         = duration_ms // 60000
        secs         = (duration_ms % 60000) // 1000

        print(f"\n  {i:02d}.  {name}")
        print(f"        {artist}  ·  {album}")
        print(f"        {mins}:{secs:02d}  ·  ★ popularity {pop}")
        print(f"        🔗 {url}")
    print("\n" + "─" * 62)


# ════════════════════════════════════════════════════════════
# MAIN
# ════════════════════════════════════════════════════════════

def run(location: str, num_tracks: int = 10, use_ollama: bool = USE_OLLAMA):
    print(f"\n  Fetching weather for '{location}'...")
    raw     = fetch_weather(location)
    weather = parse_weather(raw)
    signals = classify_weather(weather, use_ollama=use_ollama)
    print_weather(weather, signals)

    print("\n  Connecting to Spotify...")
    sp = init_spotify()
    print("  ✓  Authenticated")

    print("\n  Searching Spotify...")
    tracks = search_tracks(sp, signals["queries"], total=num_tracks)

    if not tracks:
        print("  No tracks found. Try a different location or check your queries.")
        return

    print_playlist(tracks)


if __name__ == "__main__":
    # ── Change these to whatever you want ───────────────────
    LOCATION   = "30044"   # zip code, city name, or "lat,lon"
    NUM_TRACKS = 10
    # ────────────────────────────────────────────────────────
    run(LOCATION, num_tracks=NUM_TRACKS)