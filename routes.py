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

# Spotify token cache
spotify_token = None
token_expires_at = 0

def get_spotify_token():
    """Obtain or refresh Spotify API access token via Client Credentials flow."""
    global spotify_token, token_expires_at
    if spotify_token and time.time() < token_expires_at:
        return spotify_token

    client_id = os.getenv("SPOTIFY_CLIENT_ID")
    client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")

    if not client_id or not client_secret:
        logger.warning("Missing SPOTIFY_CLIENT_ID or SPOTIFY_CLIENT_SECRET in environment")
        return None

    auth_str = f"{client_id}:{client_secret}"
    b64_auth_str = base64.b64encode(auth_str.encode("utf-8")).decode("utf-8")

    headers = {
        "Authorization": f"Basic {b64_auth_str}",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {"grant_type": "client_credentials"}

    try:
        response = requests.post(
            "https://accounts.spotify.com/api/token",
            headers=headers,
            data=data,
            timeout=10
        )
        response.raise_for_status()
        token_data = response.json()

        spotify_token = token_data["access_token"]
        expires_in = token_data.get("expires_in", 3600)
        token_expires_at = time.time() + expires_in - 60
        return spotify_token
    except Exception as e:
        logger.warning(f"Spotify token request warning: {e}")
        return None


def analyze_emotion_with_gemini(user_text: str) -> str:
    """
    Analyze user emotion and context using Google Gemini and translate it
    into a targeted 2-4 word Spotify music search query.
    """
    if not user_text or not user_text.strip():
        return "chill vibes"

    gemini_key = os.getenv("GEMINI_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={gemini_key}"
            prompt = (
                "You are an expert musical psychologist and AI DJ. "
                "Analyze the emotional state, situation, sentiment, and feelings behind the user's statement. "
                "Translate this emotion into the most effective 2 to 4 word musical vibe or genre search query for Spotify "
                "(for example: 'heartbreaking sad ballads', 'melancholy acoustic piano', 'energetic gym trap', 'late night r&b slow jams', 'euphoric feel good pop', 'peaceful ambient meditation'). "
                "Output ONLY the search query string with no quotes or explanation.\n\n"
                f"User text: \"{user_text}\""
            )
            payload = {
                "contents": [
                    {
                        "parts": [{"text": prompt}]
                    }
                ]
            }
            res = requests.post(url, json=payload, timeout=10)
            if res.status_code == 200:
                data = res.json()
                candidates = data.get("candidates", [])
                if candidates:
                    text_out = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                    if text_out:
                        cleaned = text_out.replace('"', '').replace("'", "").replace('\n', ' ').strip()
                        logger.info(f"Gemini emotion analysis: '{user_text}' -> '{cleaned}'")
                        return cleaned
        except Exception as e:
            logger.warning(f"Gemini API request failed: {e}")

    # Fallback to intelligent local keyword classification
    t = user_text.lower()
    if any(w in t for w in ["cry", "sad", "die", "building", "tears", "lonely", "hurt", "grief", "heartbreak", "down", "depressed"]):
        return "sad acoustic heartbreak"
    if any(w in t for w in ["hype", "pump", "workout", "gym", "rage", "party", "run", "fast", "trap"]):
        return "energetic trap hype"
    if any(w in t for w in ["relax", "chill", "coffee", "calm", "peace", "rest", "sleep", "unwind"]):
        return "calm ambient chill"
    if any(w in t for w in ["happy", "joy", "smile", "great", "awesome", "celebrate", "dance", "good"]):
        return "feel good happy pop"
    if any(w in t for w in ["night", "late", "dark", "r&b", "soul", "drive"]):
        return "late night r&b slow jams"

    return user_text


def curate_playlist_with_gemini(mood_query: str):
    """
    Curate 8 real, authentic songs with accurate metadata matching the exact emotion or prompt
    using Google Gemini AI when Spotify API access is restricted (e.g. 403 Developer Premium Required).
    """
    gemini_key = os.getenv("GEMINI_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={gemini_key}"
            prompt = f"""You are a master Spotify DJ and music musicologist.
Generate an authentic 8-song playlist that perfectly matches this mood/vibe: "{mood_query}".
Each song must be a real, well-known, existing song on Spotify matching the emotional feeling.

Return a valid JSON array containing exactly 8 objects with this structure:
[
  {{
    "id": "real_spotify_track_id_or_random_hash",
    "name": "Song Title",
    "artist": "Artist Name",
    "album": "Album Name",
    "duration_ms": 210000,
    "image": "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?w=600&q=80"
  }}
]

Use thematic, aesthetic Unsplash music/mood artwork URLs for the image field.
Return ONLY valid JSON (no markdown formatting, no code block wrapper, just raw JSON)."""

            payload = {
                "contents": [
                    {
                        "parts": [{"text": prompt}]
                    }
                ]
            }
            res = requests.post(url, json=payload, timeout=12)
            if res.status_code == 200:
                data = res.json()
                candidates = data.get("candidates", [])
                if candidates:
                    text_out = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                    # Strip any markdown code fences if present
                    text_out = re.sub(r"^```(json)?", "", text_out, flags=re.MULTILINE)
                    text_out = re.sub(r"```$", "", text_out, flags=re.MULTILINE).strip()
                    
                    parsed_tracks = json.loads(text_out)
                    if isinstance(parsed_tracks, list) and len(parsed_tracks) > 0:
                        track_details = []
                        track_uris = []
                        for t in parsed_tracks[:8]:
                            t_id = t.get("id") or str(random.randint(10000000, 99999999))
                            uri = f"spotify:track:{t_id}"
                            track_uris.append(uri)
                            track_details.append({
                                "id": t_id,
                                "uri": uri,
                                "name": t.get("name", "Track"),
                                "artist": t.get("artist", "Artist"),
                                "album": t.get("album", "Album"),
                                "image": t.get("image") or "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=600&q=80",
                                "duration_ms": t.get("duration_ms", 195000),
                                "preview_url": None
                            })
                        logger.info(f"Gemini curated {len(track_details)} tracks for vibe '{mood_query}'")
                        return track_uris, track_details
        except Exception as e:
            logger.warning(f"Gemini playlist curation error: {e}")

    # Fallback curated tracks
    return [], []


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
    """
    Search Spotify live or dynamically curate tracks using Gemini AI.
    Handles Spotify developer tier 403 (Active premium required) gracefully.
    """
    data = request.get_json() if request.is_json else {}
    if not data:
        data = {}
    
    raw_query = data.get("mood", "").strip()
    if not raw_query:
        raw_query = random.choice(["top hits", "viral pop", "r&b slow jams", "chill lofi", "energetic dance", "indie rock"])

    # Try Spotify Search first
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
            else:
                logger.warning(f"Spotify API returned {search_res.status_code} ({search_res.text[:100]}). Falling back to Gemini curation.")
        except Exception as e:
            logger.warning(f"Spotify query exception: {e}")

    # Fallback to Gemini AI dynamic curation
    track_uris, track_details = curate_playlist_with_gemini(raw_query)

    return jsonify({
        "tracks": track_uris,
        "track_details": track_details,
        "mood": raw_query,
        "source": "gemini-curator"
    })
