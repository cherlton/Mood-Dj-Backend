from flask import Flask,Blueprint, request, jsonify
from flask_cors import CORS
import os
from dotenv import load_dotenv
from requests.auth import HTTPBasicAuth
import requests
from openai import OpenAI  # ✅ Modern SDK
import requests
import base64
import time
import traceback


load_dotenv()


routes = Blueprint("routes", __name__)
# Initialize the OpenAI client using the modern SDK style
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

@routes.route("/analyze_mood", methods=["POST"])
def analyze_mood():
    data = request.get_json()
    user_text = data.get("text", "")

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You are a mood detection assistant."},
            {"role": "user", "content": f"What is the mood of this text: '{user_text}'? Respond with one word like: calm, happy, sad, energetic, relaxed, stressed, etc."}
        ]
    )

    mood = response.choices[0].message.content.strip()
    return jsonify({"mood": mood})



# Load Spotify API credentials from environment variables
CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID")
CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET")

if not CLIENT_ID or not CLIENT_SECRET:
    raise ValueError("Missing Spotify CLIENT_ID or CLIENT_SECRET environment variables")

# Globals to cache the access token and expiry
spotify_token = None
token_expires_at = 0

def get_spotify_token():
    global spotify_token, token_expires_at
    if spotify_token and time.time() < token_expires_at:
        return spotify_token

    auth_str = f"{CLIENT_ID}:{CLIENT_SECRET}"
    b64_auth_str = base64.b64encode(auth_str.encode()).decode()

    headers = {
        "Authorization": f"Basic {b64_auth_str}",
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {"grant_type": "client_credentials"}

    response = requests.post("https://accounts.spotify.com/api/token", headers=headers, data=data)
    response.raise_for_status()
    token_data = response.json()

    spotify_token = token_data['access_token']
    expires_in = token_data['expires_in']  # typically 3600 seconds
    token_expires_at = time.time() + expires_in - 60  # refresh 1 min before expiry

    return spotify_token
@routes.route('/get_playlist', methods=['POST'])
def get_playlist():
    data = request.get_json()
    if not data or "mood" not in data:
        return jsonify({"error": "Missing 'mood' in JSON payload"}), 400

    search_text = data["mood"]
    access_token = get_spotify_token()

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    # Search for playlists matching the mood
    params = {
        "q": search_text,
        "type": "playlist",
        "limit": 3
    }

    search_response = requests.get(
        "https://api.spotify.com/v1/search",
        headers=headers,
        params=params
    )

    if search_response.status_code != 200:
        return jsonify({
            "error": "Spotify API error during search",
            "status_code": search_response.status_code,
            "message": search_response.text
        }), search_response.status_code

    playlists = search_response.json().get("playlists", {}).get("items", [])

    if not playlists:
        return jsonify({"tracks": []})

    track_uris = []

    for playlist in playlists:
        if not playlist:
            continue  # skip None

        playlist_id = playlist.get("id")
        if not playlist_id:
            continue  # skip broken

        tracks_url = f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks"

        tracks_response = requests.get(tracks_url, headers=headers)
        if tracks_response.status_code != 200:
            continue  # skip if can't get tracks

        items = tracks_response.json().get("items", [])
        for item in items:
            track = item.get("track")
            if track and track.get("uri"):
                track_uris.append(track["uri"])

    return jsonify({"tracks": track_uris})

