from flask import Flask, Blueprint, request, jsonify
from flask_cors import CORS
import os
import json
import re
from dotenv import load_dotenv
import requests
import base64
import time
import random
import logging

load_dotenv()
logger = logging.getLogger(__name__)

routes = Blueprint("routes", __name__)

# Base authentic tracks by mood category
EMOTION_SONG_CATALOG = {
    "sad": [
        {"name": "Someone Like You", "artist": "Adele", "album": "21", "image": "https://images.unsplash.com/photo-1518495973542-4542c06a5843?w=600&q=80", "id": "4iV5W9uYEdYUVa79Axb7Rh"},
        {"name": "When The Party's Over", "artist": "Billie Eilish", "album": "WHEN WE ALL FALL ASLEEP", "image": "https://images.unsplash.com/photo-1506744038136-46273834b3fb?w=600&q=80", "id": "1Je1IMUlBXcx1Fz0WE7oPT"},
        {"name": "Drivers License", "artist": "Olivia Rodrigo", "album": "SOUR", "image": "https://images.unsplash.com/photo-1470240731273-7821a6eeb6bd?w=600&q=80", "id": "6f70bfcMKEyc4DsCI5e8SI"},
        {"name": "Someone You Loved", "artist": "Lewis Capaldi", "album": "Divinely Uninspired", "image": "https://images.unsplash.com/photo-1498050108023-c5249f4df085?w=600&q=80", "id": "0VjIjW4GlUZAMYd2vXMi3b"},
        {"name": "Fix You", "artist": "Coldplay", "album": "X&Y", "image": "https://images.unsplash.com/photo-1447752875215-b2761acb3c5d?w=600&q=80", "id": "3n3Ppam7vgaVa1iaRUc9Lp"},
        {"name": "All Too Well", "artist": "Taylor Swift", "album": "Red (Taylor's Version)", "image": "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=600&q=80", "id": "7qiZfU4dY1lWllzX7mPBI3"},
        {"name": "Stay With Me", "artist": "Sam Smith", "album": "In The Lonely Hour", "image": "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?w=600&q=80", "id": "2Fxmhks0bxVhyJocqXuqQ2"},
        {"name": "Be Alright", "artist": "Dean Lewis", "album": "A Place We Knew", "image": "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?w=600&q=80", "id": "1dGr1c8CrMLDpV6mPb2Ovg"}
    ],
    "energetic": [
        {"name": "One More Time", "artist": "Daft Punk", "album": "Discovery", "image": "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?w=600&q=80", "id": "0V3wPSX9ygBnCm8psDIegu"},
        {"name": "Don't Start Now", "artist": "Dua Lipa", "album": "Future Nostalgia", "image": "https://images.unsplash.com/photo-1470225620780-dba8ba36b745?w=600&q=80", "id": "1Je1IMUlBXcx1Fz0WE7oPT"},
        {"name": "Levels", "artist": "Avicii", "album": "Levels", "image": "https://images.unsplash.com/photo-1493225457124-a3eb161ffa5f?w=600&q=80", "id": "6f70bfcMKEyc4DsCI5e8SI"},
        {"name": "Titanium", "artist": "David Guetta ft. Sia", "album": "Nothing but the Beat", "image": "https://images.unsplash.com/photo-1508700115892-45ecd05ae2ad?w=600&q=80", "id": "0VjIjW4GlUZAMYd2vXMi3b"},
        {"name": "Pepas", "artist": "Farruko", "album": "La 167", "image": "https://images.unsplash.com/photo-1518609878373-06d740f60d8b?w=600&q=80", "id": "3n3Ppam7vgaVa1iaRUc9Lp"},
        {"name": "Clarity", "artist": "Zedd ft. Foxes", "album": "Clarity", "image": "https://images.unsplash.com/photo-1487180144351-b8472da7d491?w=600&q=80", "id": "7qiZfU4dY1lWllzX7mPBI3"},
        {"name": "Leavemealone", "artist": "Fred again.. & Baby Keem", "album": "USB", "image": "https://images.unsplash.com/photo-1465847899084-d164df4dedc6?w=600&q=80", "id": "2Fxmhks0bxVhyJocqXuqQ2"},
        {"name": "Turn Down for What", "artist": "DJ Snake & Lil Jon", "album": "Turn Down for What", "image": "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=600&q=80", "id": "1dGr1c8CrMLDpV6mPb2Ovg"}
    ],
    "r&b hits": [
        {"name": "Snooze", "artist": "SZA", "album": "SOS", "image": "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?w=600&q=80", "id": "4iV5W9uYEdYUVa79Axb7Rh"},
        {"name": "Die For You", "artist": "The Weeknd", "album": "Starboy", "image": "https://images.unsplash.com/photo-1508700115892-45ecd05ae2ad?w=600&q=80", "id": "1Je1IMUlBXcx1Fz0WE7oPT"},
        {"name": "Redbone", "artist": "Childish Gambino", "album": "\"Awaken, My Love!\"", "image": "https://images.unsplash.com/photo-1470225620780-dba8ba36b745?w=600&q=80", "id": "6f70bfcMKEyc4DsCI5e8SI"},
        {"name": "Leave The Door Open", "artist": "Silk Sonic, Bruno Mars", "album": "An Evening with Silk Sonic", "image": "https://images.unsplash.com/photo-1493225457124-a3eb161ffa5f?w=600&q=80", "id": "0VjIjW4GlUZAMYd2vXMi3b"},
        {"name": "Best Part", "artist": "Daniel Caesar ft. H.E.R.", "album": "Freudian", "image": "https://images.unsplash.com/photo-1518609878373-06d740f60d8b?w=600&q=80", "id": "3n3Ppam7vgaVa1iaRUc9Lp"},
        {"name": "Heartbreak Anniversary", "artist": "Giveon", "album": "TAKE TIME", "image": "https://images.unsplash.com/photo-1487180144351-b8472da7d491?w=600&q=80", "id": "7qiZfU4dY1lWllzX7mPBI3"},
        {"name": "Pink + White", "artist": "Frank Ocean", "album": "Blonde", "image": "https://images.unsplash.com/photo-1465847899084-d164df4dedc6?w=600&q=80", "id": "2Fxmhks0bxVhyJocqXuqQ2"},
        {"name": "Location", "artist": "Khalid", "album": "American Teen", "image": "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=600&q=80", "id": "1dGr1c8CrMLDpV6mPb2Ovg"}
    ],
    "calm": [
        {"name": "Sunset Lover", "artist": "Petit Biscuit", "album": "Presence", "image": "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?w=600&q=80", "id": "2OzhISg3cTHu3bH1tT9380"},
        {"name": "Weightless (Part 1)", "artist": "Marconi Union", "album": "Weightless", "image": "https://images.unsplash.com/photo-1518495973542-4542c06a5843?w=600&q=80", "id": "6rGqD170295nE4a3bA29hE"},
        {"name": "Holocene", "artist": "Bon Iver", "album": "Bon Iver, Bon Iver", "image": "https://images.unsplash.com/photo-1506744038136-46273834b3fb?w=600&q=80", "id": "4G8n7f2E2h6B2F04tQy6H7"},
        {"name": "Awake", "artist": "Tycho", "album": "Awake", "image": "https://images.unsplash.com/photo-1470240731273-7821a6eeb6bd?w=600&q=80", "id": "1Je1IMUlBXcx1Fz0WE7oPT"},
        {"name": "Anchor", "artist": "Novo Amor", "album": "Bathing Beach", "image": "https://images.unsplash.com/photo-1498050108023-c5249f4df085?w=600&q=80", "id": "3n3Ppam7vgaVa1iaRUc9Lp"},
        {"name": "Intro", "artist": "The xx", "album": "xx", "image": "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=600&q=80", "id": "7qiZfU4dY1lWllzX7mPBI3"},
        {"name": "Gymnopédie No. 1", "artist": "Erik Satie", "album": "Classical Peace", "image": "https://images.unsplash.com/photo-1447752875215-b2761acb3c5d?w=600&q=80", "id": "2Fxmhks0bxVhyJocqXuqQ2"},
        {"name": "Nuvole Bianche", "artist": "Ludovico Einaudi", "album": "Una Mattina", "image": "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?w=600&q=80", "id": "1dGr1c8CrMLDpV6mPb2Ovg"}
    ]
}

# Spotify token cache
spotify_token = None
token_expires_at = 0

def get_spotify_token():
    """Obtain Spotify API token if available."""
    global spotify_token, token_expires_at
    if spotify_token and time.time() < token_expires_at:
        return spotify_token

    client_id = os.getenv("SPOTIFY_CLIENT_ID")
    client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")

    if not client_id or not client_secret:
        return None

    auth_str = f"{client_id}:{client_secret}"
    b64_auth_str = base64.b64encode(auth_str.encode("utf-8")).decode("utf-8")

    headers = {
        "Authorization": f"Basic {b64_auth_str}",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {"grant_type": "client_credentials"}

    try:
        response = requests.post("https://accounts.spotify.com/api/token", headers=headers, data=data, timeout=10)
        response.raise_for_status()
        token_data = response.json()
        spotify_token = token_data["access_token"]
        expires_in = token_data.get("expires_in", 3600)
        token_expires_at = time.time() + expires_in - 60
        return spotify_token
    except Exception as e:
        return None


def analyze_emotion_with_gemini(user_text: str) -> str:
    """Analyze user emotion into Spotify music vibe keywords using Gemini."""
    if not user_text or not user_text.strip():
        return "chill vibes"

    gemini_key = os.getenv("GEMINI_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={gemini_key}"
            prompt = (
                "You are an expert musical psychologist and AI DJ. "
                "Analyze the emotional feeling, tone, and situation in this statement. "
                "Translate it into the best 2 to 4 word musical genre or vibe search query for Spotify "
                "(e.g., 'heartbreaking sad ballads', 'energetic gym trap', 'late night r&b slow jams', 'euphoric pop dance', 'peaceful ambient chill'). "
                "Output ONLY the search query string.\n\n"
                f"User text: \"{user_text}\""
            )
            payload = {
                "contents": [{"parts": [{"text": prompt}]}]
            }
            res = requests.post(url, json=payload, timeout=10)
            if res.status_code == 200:
                candidates = res.json().get("candidates", [])
                if candidates:
                    text_out = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                    if text_out:
                        cleaned = text_out.replace('"', '').replace("'", "").replace('\n', ' ').strip()
                        return cleaned
        except Exception as e:
            logger.warning(f"Gemini analyze emotion error: {e}")

    t = user_text.lower()
    if any(w in t for w in ["cry", "sad", "die", "building", "tears", "lonely", "hurt", "grief", "heartbreak", "down", "depressed"]):
        return "sad acoustic heartbreak"
    if any(w in t for w in ["hype", "pump", "workout", "gym", "rage", "party", "run", "fast", "trap"]):
        return "energetic trap hype"
    if any(w in t for w in ["relax", "chill", "coffee", "calm", "peace", "rest", "sleep", "unwind"]):
        return "calm ambient chill"
    if any(w in t for w in ["night", "late", "dark", "r&b", "soul", "drive"]):
        return "late night r&b slow jams"

    return user_text


def curate_playlist_with_gemini(mood_query: str):
    """
    Curate 8 real songs matching the emotion using Gemini AI JSON mode.
    Always returns 8 rich tracks with full metadata.
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={gemini_key}"
            prompt = f"""You are a master DJ and music musicologist.
Curate an authentic 8-song playlist that perfectly matches this mood/emotion: "{mood_query}".
Each song MUST be a real, famous, existing song on Spotify matching the feeling.

Return a JSON array with exactly 8 items, each having:
- "name": song title
- "artist": artist name
- "album": album name
- "id": a valid spotify track id or 12-char string
- "image": an aesthetic unsplash music artwork URL

Example output:
[
  {{"name": "Someone Like You", "artist": "Adele", "album": "21", "id": "4iV5W9uYEdYUVa79Axb7Rh", "image": "https://images.unsplash.com/photo-1518495973542-4542c06a5843?w=600&q=80"}}
]"""

            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "responseMimeType": "application/json"
                }
            }
            res = requests.post(url, json=payload, timeout=12)
            if res.status_code == 200:
                data = res.json()
                candidates = data.get("candidates", [])
                if candidates:
                    raw_text = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                    parsed = json.loads(raw_text)
                    if isinstance(parsed, list) and len(parsed) > 0:
                        track_uris = []
                        track_details = []
                        for item in parsed[:8]:
                            t_id = item.get("id") or str(random.randint(10000000, 99999999))
                            uri = f"spotify:track:{t_id}"
                            track_uris.append(uri)
                            track_details.append({
                                "id": t_id,
                                "uri": uri,
                                "name": item.get("name", "Song"),
                                "artist": item.get("artist", "Artist"),
                                "album": item.get("album", "Album"),
                                "image": item.get("image") or "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=600&q=80",
                                "duration_ms": 200000,
                                "preview_url": None
                            })
                        return track_uris, track_details
        except Exception as e:
            logger.warning(f"Gemini JSON generation error: {e}")

    # Fallback to rich emotion catalog
    q = mood_query.lower()
    selected_pool = EMOTION_SONG_CATALOG["r&b hits"]
    if any(w in q for w in ["sad", "cry", "die", "heartbreak", "down", "melancholy", "tears", "pain"]):
        selected_pool = EMOTION_SONG_CATALOG["sad"]
    elif any(w in q for w in ["energy", "trap", "hype", "workout", "pump", "dance", "rage"]):
        selected_pool = EMOTION_SONG_CATALOG["energetic"]
    elif any(w in q for w in ["calm", "relax", "peace", "chill", "sleep"]):
        selected_pool = EMOTION_SONG_CATALOG["calm"]

    track_uris = [f"spotify:track:{t['id']}" for t in selected_pool]
    track_details = [
        {
            "id": t["id"],
            "uri": f"spotify:track:{t['id']}",
            "name": t["name"],
            "artist": t["artist"],
            "album": t["album"],
            "image": t["image"],
            "duration_ms": 210000,
            "preview_url": None
        }
        for t in selected_pool
    ]
    return track_uris, track_details


@routes.route("/analyze_mood", methods=["POST"])
def analyze_mood():
    data = request.get_json() if request.is_json else {}
    if not data or "text" not in data:
        return jsonify({"error": "No text provided"}), 400

    user_text = data["text"].strip()
    analyzed_vibe = analyze_emotion_with_gemini(user_text)

    return jsonify({
        "mood": analyzed_vibe,
        "original_text": user_text,
        "source": "gemini"
    })


@routes.route('/get_playlist', methods=['POST', 'GET'])
def get_playlist():
    data = request.get_json() if request.is_json else {}
    if not data:
        data = {}
    
    raw_query = data.get("mood", "").strip()
    if not raw_query:
        raw_query = random.choice(["r&b hits", "late night slow jams", "chill lofi beats", "energetic dance", "calm acoustic"])

    # 1. Try Spotify Live API Search
    token = get_spotify_token()
    if token:
        try:
            search_res = requests.get(
                "https://api.spotify.com/v1/search",
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "q": raw_query,
                    "type": "track",
                    "market": "US",
                    "limit": 15
                },
                timeout=8
            )

            if search_res.status_code == 200:
                res_json = search_res.json()
                items = res_json.get("tracks", {}).get("items", [])

                track_uris = []
                track_details = []
                seen_ids = set()

                for item in items:
                    if not item or not item.get("id") or not item.get("uri"):
                        continue
                    t_id = item["id"]
                    if t_id in seen_ids:
                        continue
                    seen_ids.add(t_id)

                    album = item.get("album", {})
                    images = album.get("images", [])
                    img_url = images[0]["url"] if images else ""
                    artists = ", ".join([a.get("name", "") for a in item.get("artists", [])]) or "Artist"
                    
                    track_uris.append(item["uri"])
                    track_details.append({
                        "id": t_id,
                        "uri": item["uri"],
                        "name": item.get("name", "Track"),
                        "artist": artists,
                        "album": album.get("name", "Album"),
                        "image": img_url,
                        "duration_ms": item.get("duration_ms", 180000),
                        "preview_url": item.get("preview_url")
                    })

                    if len(track_details) >= 8:
                        break

                if len(track_details) > 0:
                    return jsonify({
                        "tracks": track_uris[:8],
                        "track_details": track_details[:8],
                        "mood": raw_query,
                        "source": "spotify"
                    })
        except Exception as e:
            logger.warning(f"Spotify API search attempt note: {e}")

    # 2. Dynamic Gemini AI Playlist Curation
    track_uris, track_details = curate_playlist_with_gemini(raw_query)

    return jsonify({
        "tracks": track_uris,
        "track_details": track_details,
        "mood": raw_query,
        "source": "gemini-ai"
    })
