from flask import Flask, Blueprint, request, jsonify
from flask_cors import CORS
import os
from dotenv import load_dotenv
import requests
import base64
import time
import random
import logging
from openai import OpenAI

load_dotenv()
logger = logging.getLogger(__name__)

routes = Blueprint("routes", __name__)

# Initialize the OpenAI client safely
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = None
if OPENAI_API_KEY:
    try:
        client = OpenAI(api_key=OPENAI_API_KEY)
    except Exception as e:
        logger.warning(f"Could not initialize OpenAI client: {e}")

# Robust local semantic mood classifier for 429 / quota limit fallback
def classify_mood_fallback(user_text: str) -> str:
    """Analyze mood using semantic text patterns when AI API quota is unavailable."""
    if not user_text:
        return "relaxed"
    
    t = user_text.lower()
    
    keywords = {
        "happy": ["happy", "joy", "great", "awesome", "cheerful", "sunny", "celebrate", "fun", "glad", "smile", "upbeat", "good"],
        "energetic": ["energetic", "hype", "pumped", "workout", "gym", "run", "fast", "party", "dance", "electronic", "rage", "power"],
        "calm": ["calm", "peace", "peaceful", "quiet", "serene", "meditation", "soothing", "soft", "gentle", "chill"],
        "relaxed": ["relax", "chill", "coffee", "cozy", "easy", "evening", "slow", "rest", "unwind", "mellow", "lay back"],
        "sad": ["sad", "depressed", "cry", "tears", "lonely", "down", "heartbreak", "miss", "grief", "gloomy", "melancholy"],
        "stressed": ["stress", "anxious", "overwhelmed", "deadline", "busy", "pressure", "tired", "exhausted", "burnout"],
        "confident": ["confident", "boss", "unstoppable", "strong", "win", "success", "ambitious", "proud"],
        "romantic": ["love", "romance", "crush", "date", "sweetheart", "kiss", "passion", "sensual", "heart"],
        "focus": ["focus", "study", "code", "work", "read", "concentrate", "lofi", "ambient", "brain"],
        "nostalgic": ["nostalgia", "memories", "throwback", "retro", "old times", "vintage", "childhood", "flashback"]
    }
    
    for mood, words in keywords.items():
        if any(w in t for w in words):
            return mood
            
    return "relaxed"


@routes.route("/analyze_mood", methods=["POST"])
def analyze_mood():
    data = request.get_json() or {}
    user_text = data.get("text", "")
    
    if not user_text:
        return jsonify({"mood": "relaxed"})

    # Try OpenAI API with fallback for 429 RateLimit/Quota error
    if client:
        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a mood detection assistant. Respond with exactly one single word like: happy, energetic, calm, sad, relaxed, stressed, confident, romantic, focus, nostalgic."},
                    {"role": "user", "content": f"What is the mood of this text: '{user_text}'?"}
                ],
                max_tokens=20,
                temperature=0.3
            )
            mood = response.choices[0].message.content.strip().lower()
            return jsonify({"mood": mood, "source": "openai"})
        except Exception as e:
            logger.warning(f"OpenAI error ({type(e).__name__}): {e}. Using intelligent local classifier.")

    # Fallback to local semantic mood classifier
    mood = classify_mood_fallback(user_text)
    return jsonify({"mood": mood, "source": "local-classifier"})


# Spotify API Credentials
CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")

spotify_token = None
token_expires_at = 0

def get_spotify_token():
    global spotify_token, token_expires_at
    if spotify_token and time.time() < token_expires_at:
        return spotify_token

    if not CLIENT_ID or not CLIENT_SECRET:
        logger.error("Missing Spotify credentials in .env")
        return None

    auth_str = f"{CLIENT_ID}:{CLIENT_SECRET}"
    b64_auth_str = base64.b64encode(auth_str.encode()).decode()

    headers = {
        "Authorization": f"Basic {b64_auth_str}",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {"grant_type": "client_credentials"}

    try:
        response = requests.post("https://accounts.spotify.com/api/token", headers=headers, data=data, timeout=10)
        response.raise_for_status()
        token_data = response.json()

        spotify_token = token_data['access_token']
        expires_in = token_data.get('expires_in', 3600)
        token_expires_at = time.time() + expires_in - 60
        return spotify_token
    except Exception as e:
        logger.error(f"Failed to get Spotify token: {e}")
        return None


# Default fallback curated tracks (8 tracks)
FALLBACK_TRACKS = [
    {
        "id": "4iV5W9uYEdYUVa79Axb7Rh",
        "uri": "spotify:track:4iV5W9uYEdYUVa79Axb7Rh",
        "name": "Vocal Studies & Uprock",
        "artist": "Prefuse 73",
        "album": "One Word Extinguisher",
        "image": "https://i.scdn.co/image/ab67616d0000b2734185adadba1ba740ef82c2b3",
        "duration_ms": 204000
    },
    {
        "id": "1Je1IMUlBXcx1Fz0WE7oPT",
        "uri": "spotify:track:1Je1IMUlBXcx1Fz0WE7oPT",
        "name": "Temples of Light",
        "artist": "Lone",
        "album": "Levitate",
        "image": "https://i.scdn.co/image/ab67616d0000b273b567d1d2ff2886f345517e47",
        "duration_ms": 241000
    },
    {
        "id": "6f70bfcMKEyc4DsCI5e8SI",
        "uri": "spotify:track:6f70bfcMKEyc4DsCI5e8SI",
        "name": "Earth Tones",
        "artist": "Lenzman",
        "album": "Earth Tones EP",
        "image": "https://i.scdn.co/image/ab67616d0000b273c50953a817ba416c141753bb",
        "duration_ms": 218000
    },
    {
        "id": "0VjIjW4GlUZAMYd2vXMi3b",
        "uri": "spotify:track:0VjIjW4GlUZAMYd2vXMi3b",
        "name": "Blinding Lights",
        "artist": "The Weeknd",
        "album": "After Hours",
        "image": "https://i.scdn.co/image/ab67616d0000b2738863bc11d2aa12b54f5aeb36",
        "duration_ms": 200000
    },
    {
        "id": "3n3Ppam7vgaVa1iaRUc9Lp",
        "uri": "spotify:track:3n3Ppam7vgaVa1iaRUc9Lp",
        "name": "Mr. Brightside",
        "artist": "The Killers",
        "album": "Hot Fuss",
        "image": "https://i.scdn.co/image/ab67616d0000b273cc351fde96b4fb34d0b13d2f",
        "duration_ms": 222000
    },
    {
        "id": "7qiZfU4dY1lWllzX7mPBI3",
        "uri": "spotify:track:7qiZfU4dY1lWllzX7mPBI3",
        "name": "Shape of You",
        "artist": "Ed Sheeran",
        "album": "÷ (Divide)",
        "image": "https://i.scdn.co/image/ab67616d0000b273ba5db46f4b838ef6027e6f96",
        "duration_ms": 233000
    },
    {
        "id": "2Fxmhks0bxVhyJocqXuqQ2",
        "uri": "spotify:track:2Fxmhks0bxVhyJocqXuqQ2",
        "name": "Bad Guy",
        "artist": "Billie Eilish",
        "album": "WHEN WE ALL FALL ASLEEP",
        "image": "https://i.scdn.co/image/ab67616d0000b27350a3147b4edd7777e60c22da",
        "duration_ms": 194000
    },
    {
        "id": "1dGr1c8CrMLDpV6mPb2Ovg",
        "uri": "spotify:track:1dGr1c8CrMLDpV6mPb2Ovg",
        "name": "Starboy",
        "artist": "The Weeknd ft. Daft Punk",
        "album": "Starboy",
        "image": "https://i.scdn.co/image/ab67616d0000b2734718e2b124f79258be7bc452",
        "duration_ms": 230000
    }
]


@routes.route('/get_playlist', methods=['POST', 'GET'])
def get_playlist():
    data = request.get_json() if request.is_json else {}
    if not data:
        data = {}
    
    # If no mood is provided, choose a random discovery mood to return 8 random playlist tracks
    random_discovery_moods = ["r&b hits", "chill vibes", "late night", "energetic dance", "acoustic soul", "focus beats", "lo-fi jazz", "summer groove"]
    search_text = data.get("mood", "").strip()
    if not search_text:
        search_text = random.choice(random_discovery_moods)

    access_token = get_spotify_token()
    if not access_token:
        # Fallback to local 8 tracks if Spotify token fails
        return jsonify({
            "tracks": [t["uri"] for t in FALLBACK_TRACKS[:8]],
            "track_details": FALLBACK_TRACKS[:8],
            "mood": search_text
        })

    headers = {"Authorization": f"Bearer {access_token}"}

    try:
        # Search for playlists or tracks matching the mood
        search_response = requests.get(
            "https://api.spotify.com/v1/search",
            headers=headers,
            params={"q": search_text, "type": "playlist,track", "limit": 8},
            timeout=10
        )

        if search_response.status_code != 200:
            return jsonify({
                "tracks": [t["uri"] for t in FALLBACK_TRACKS[:8]],
                "track_details": FALLBACK_TRACKS[:8],
                "mood": search_text
            })

        res_json = search_response.json()
        playlists = res_json.get("playlists", {}).get("items", [])
        direct_tracks = res_json.get("tracks", {}).get("items", [])

        track_uris = []
        track_details = []
        seen_ids = set()

        # Helper to add track with rich metadata
        def add_track_meta(t):
            if not t or not t.get("uri") or t.get("id") in seen_ids:
                return
            t_id = t.get("id")
            seen_ids.add(t_id)
            track_uris.append(t["uri"])
            
            # Extract high quality album image
            images = t.get("album", {}).get("images", [])
            img_url = images[0]["url"] if images else "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=400&q=80"
            
            artists = ", ".join([a["name"] for a in t.get("artists", [])]) or "Artist"
            
            track_details.append({
                "id": t_id,
                "uri": t["uri"],
                "name": t.get("name", "Unknown Track"),
                "artist": artists,
                "album": t.get("album", {}).get("name", "Album"),
                "image": img_url,
                "duration_ms": t.get("duration_ms", 180000),
                "preview_url": t.get("preview_url")
            })

        # Process direct search tracks first
        for t in direct_tracks:
            add_track_meta(t)
            if len(track_details) >= 8:
                break

        # If we still need more tracks to reach 8, fetch from playlists
        if len(track_details) < 8 and playlists:
            for pl in playlists:
                if not pl or not pl.get("id"):
                    continue
                pl_id = pl["id"]
                tracks_res = requests.get(f"https://api.spotify.com/v1/playlists/{pl_id}/tracks", headers=headers, params={"limit": 10}, timeout=8)
                if tracks_res.status_code == 200:
                    items = tracks_res.json().get("items", [])
                    for item in items:
                        t = item.get("track")
                        add_track_meta(t)
                        if len(track_details) >= 8:
                            break
                if len(track_details) >= 8:
                    break

        # Fallback if no tracks found
        if not track_details:
            track_details = FALLBACK_TRACKS[:8]
            track_uris = [t["uri"] for t in track_details]

        # Enforce exact 8 tracks limit as requested
        return jsonify({
            "tracks": track_uris[:8],
            "track_details": track_details[:8],
            "mood": search_text
        })

    except Exception as e:
        logger.error(f"Error fetching Spotify tracks: {e}")
        return jsonify({
            "tracks": [t["uri"] for t in FALLBACK_TRACKS[:8]],
            "track_details": FALLBACK_TRACKS[:8],
            "mood": search_text
        })
