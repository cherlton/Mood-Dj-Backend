from flask import Flask, Blueprint, request, jsonify
from flask_cors import CORS
import os
import json
from dotenv import load_dotenv
import requests
import base64
import time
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
        return spotify_token, None

    client_id = os.getenv("SPOTIFY_CLIENT_ID")
    client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")

    if not client_id or not client_secret:
        err_msg = "Missing SPOTIFY_CLIENT_ID or SPOTIFY_CLIENT_SECRET in backend .env file."
        logger.error(err_msg)
        return None, err_msg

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
        if response.status_code != 200:
            err_msg = f"Spotify Token Request Failed ({response.status_code}): {response.text}"
            logger.error(err_msg)
            return None, err_msg

        token_data = response.json()
        spotify_token = token_data.get("access_token")
        expires_in = token_data.get("expires_in", 3600)
        token_expires_at = time.time() + expires_in - 60
        return spotify_token, None
    except Exception as e:
        err_msg = f"Spotify connection error: {str(e)}"
        logger.error(err_msg)
        return None, err_msg


def generate_spotify_search_query_with_gemini(user_text: str) -> str:
    """
    Use Google Gemini AI to analyze what the user said (emotion, feelings, artist name,
    situation, genre) and translate it into the optimal search query string for the Spotify API.
    """
    if not user_text or not user_text.strip():
        return "chill r&b"

    gemini_key = os.getenv("GEMINI_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={gemini_key}"
            prompt = (
                "You are an expert AI Music DJ and Spotify Search Optimizer. "
                "Analyze the user's text or spoken feelings. "
                "Convert what they said into the most effective search query string for Spotify's Search API to return the best matching songs.\n\n"
                "RULES:\n"
                "1. If a specific artist is mentioned (e.g. 'Summer Walker late night', 'Tupac sad music', 'Eminem rap battle'), "
                "include the exact artist name with the specific emotion/vibe keyword (e.g. 'Summer Walker late night', 'Tupac sad', 'Eminem rap battle').\n"
                "2. If the user expresses a deep emotion or situation (e.g. 'feel like crying man', 'throwing myself off a building', 'broken heart'), "
                "translate it into a powerful musical search term (e.g. 'sad heartbreaking piano acoustic', 'melancholy tearjerker ballads').\n"
                "3. Output ONLY the Spotify search query text with no quotes, explanations, or extra punctuation.\n\n"
                f"User said: \"{user_text}\""
            )
            payload = {
                "contents": [{"parts": [{"text": prompt}]}]
            }
            res = requests.post(url, json=payload, timeout=10)
            if res.status_code == 200:
                data = res.json()
                candidates = data.get("candidates", [])
                if candidates:
                    text_out = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                    if text_out:
                        cleaned = text_out.replace('"', '').replace("'", "").replace('\n', ' ').strip()
                        logger.info(f"Gemini translated '{user_text}' -> Spotify query '{cleaned}'")
                        return cleaned
        except Exception as e:
            logger.warning(f"Gemini API translation error: {e}")

    # Fallback to user text directly
    return user_text


@routes.route("/analyze_mood", methods=["POST"])
def analyze_mood():
    """
    Endpoint: Gemini analyzes user text/voice and returns optimal Spotify search query.
    """
    data = request.get_json() if request.is_json else {}
    if not data or "text" not in data:
        return jsonify({"error": "No text provided"}), 400

    user_text = data["text"].strip()
    spotify_query = generate_spotify_search_query_with_gemini(user_text)

    return jsonify({
        "mood": spotify_query,
        "original_text": user_text,
        "source": "gemini"
    })


@routes.route('/get_playlist', methods=['POST', 'GET'])
def get_playlist():
    """
    Endpoint: Executes direct live search on Spotify API using the Gemini-generated search query.
    Returns authentic Spotify track details and cover artwork, or clear specific error messages if Spotify fails.
    """
    data = request.get_json() if request.is_json else {}
    if not data:
        data = {}
    
    raw_query = data.get("mood", "").strip()
    if not raw_query:
        raw_query = "top hits"

    # Step 1: Obtain Spotify API token
    token, token_err = get_spotify_token()
    if not token:
        return jsonify({
            "error": "Spotify Authentication Failed",
            "message": token_err or "Unable to connect to Spotify. Please check your Spotify Client ID and Secret in .env.",
            "tracks": [],
            "track_details": [],
            "mood": raw_query
        }), 500

    # Step 2: Query Spotify Web Search API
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
            timeout=10
        )

        # Handle Spotify API errors specifically
        if search_res.status_code != 200:
            error_detail = search_res.text
            try:
                error_json = search_res.json()
                error_detail = error_json.get("error", {}).get("message", search_res.text)
            except Exception:
                pass

            if search_res.status_code == 403:
                user_friendly_msg = "Spotify API returned 403 Forbidden: Spotify Developer Policy requires an active Premium subscription for the app owner in development mode. Please ensure your Spotify account is set up with Premium or check app permissions."
            elif search_res.status_code == 401:
                user_friendly_msg = "Spotify API returned 401 Unauthorized: Access token expired or invalid."
            elif search_res.status_code == 429:
                user_friendly_msg = "Spotify API returned 429 Rate Limit: Too many requests sent to Spotify. Please wait a moment."
            else:
                user_friendly_msg = f"Spotify API Search Error ({search_res.status_code}): {error_detail}"

            logger.error(f"Spotify Search Failed: {user_friendly_msg}")

            return jsonify({
                "error": "Spotify API Error",
                "message": user_friendly_msg,
                "status_code": search_res.status_code,
                "tracks": [],
                "track_details": [],
                "mood": raw_query
            }), search_res.status_code

        # Step 3: Parse real Spotify tracks & CDN album covers
        res_json = search_res.json()
        items = res_json.get("tracks", {}).get("items", [])

        if not items:
            return jsonify({
                "error": "No tracks found",
                "message": f"Spotify found no songs matching the query '{raw_query}'. Try a different phrase or artist name.",
                "tracks": [],
                "track_details": [],
                "mood": raw_query
            }), 404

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
            # Direct Spotify CDN cover image URL (https://i.scdn.co/image/...)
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

        return jsonify({
            "tracks": track_uris[:8],
            "track_details": track_details[:8],
            "mood": raw_query,
            "source": "spotify-api"
        }), 200

    except requests.exceptions.Timeout:
        return jsonify({
            "error": "Spotify Timeout",
            "message": "Spotify API took too long to respond. Please check your internet connection.",
            "tracks": [],
            "track_details": [],
            "mood": raw_query
        }), 504
    except Exception as e:
        logger.error(f"Unexpected Spotify API error: {e}")
        return jsonify({
            "error": "Spotify Search Exception",
            "message": f"An unexpected error occurred when querying Spotify: {str(e)}",
            "tracks": [],
            "track_details": [],
            "mood": raw_query
        }), 500
