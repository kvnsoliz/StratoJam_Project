# ATMOSPHÈRE 🌦️🎵
Weather-based Spotify music recommender — VS Code / local Python build.

---

## Setup

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Configure your .env
Your API keys are already in `.env`. If you need to update them:
```
WEATHER_API_KEY=your_weatherapi_key
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret
```

### 3. Add the redirect URI to your Spotify app
1. Go to https://developer.spotify.com/dashboard
2. Open your app → **Edit Settings**
3. Under **Redirect URIs**, add: `http://localhost:8888/callback`
4. Click **Save**

> ⚠️ This step is required. Without it, Spotify will reject the OAuth login.

### 4. (Optional) Set up Ollama for AI-generated queries
1. Download Ollama from https://ollama.com
2. Pull a model:
   ```bash
   ollama pull llama3.2
   ```
3. Make sure Ollama is running before you run the script.
   The script will gracefully fall back to built-in queries if Ollama is unavailable.

---

## Run
```bash
python atmospherE.py
```

On first run, a browser window will open for Spotify login. After you approve,
the token is cached in `.spotify_cache` — future runs skip the browser step.

---

## Configuration (top of atmospherE.py)
| Variable | Default | Description |
|---|---|---|
| `LOCATION` | `"30044"` | Zip code, city name, or `"lat,lon"` |
| `NUM_TRACKS` | `10` | How many songs to return |
| `USE_OLLAMA` | `True` | Toggle AI query generation on/off |
| `OLLAMA_MODEL` | `"llama3.2"` | Which local model to use |

---

## How Ollama works
When `USE_OLLAMA = True`, before searching Spotify the script sends the full
weather data (condition, temperature, time of day, humidity, wind, etc.) to
your local Ollama model and asks it to generate 6 creative, specific Spotify
search queries. These are blended with 2 hardcoded anchor queries to keep
results grounded. If Ollama is unavailable, it falls back silently.

---

## File structure
```
atmospherE/
├── atmospherE.py      # main script
├── requirements.txt   # dependencies
├── .env               # API keys (never commit this)
├── .gitignore         # excludes .env and cache
└── README.md          # this file
```
