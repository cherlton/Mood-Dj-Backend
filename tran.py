from flask import Blueprint, request, jsonify
import os
import requests
import time
from dotenv import load_dotenv
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Create blueprint
tran = Blueprint("tran", __name__)

# AssemblyAI configuration
ASSEMBLYAI_API_KEY = os.getenv("ASSEMBLYAI_API_KEY")
ASSEMBLYAI_BASE_URL = "https://api.assemblyai.com/v2"
UPLOAD_ENDPOINT = f"{ASSEMBLYAI_BASE_URL}/upload"
TRANSCRIPT_ENDPOINT = f"{ASSEMBLYAI_BASE_URL}/transcript"

ASSEMBLYAI_HEADERS = {
    "authorization": ASSEMBLYAI_API_KEY,
    "content-type": "application/json"
}

UPLOAD_HEADERS = {
    "authorization": ASSEMBLYAI_API_KEY
}


class TranscriptionError(Exception):
    """Custom exception for transcription errors"""
    pass


def upload_audio_file(audio_data):
    """Upload audio file to AssemblyAI and return upload URL"""
    try:
        response = requests.post(
            UPLOAD_ENDPOINT,
            headers=UPLOAD_HEADERS,
            data=audio_data,
            timeout=30
        )
        response.raise_for_status()
        return response.json().get('upload_url')
    except requests.RequestException as e:
        logger.error(f"Failed to upload audio: {e}")
        raise TranscriptionError(f"Audio upload failed: {str(e)}")


def request_transcription(upload_url, language="en"):
    """Request transcription from AssemblyAI"""
    transcript_config = {
        "audio_url": upload_url,
        "language_code": language,
        "punctuate": True,
        "format_text": True
    }
    
    try:
        response = requests.post(
            TRANSCRIPT_ENDPOINT,
            json=transcript_config,
            headers=ASSEMBLYAI_HEADERS,
            timeout=30
        )
        response.raise_for_status()
        return response.json().get('id')
    except requests.RequestException as e:
        logger.error(f"Failed to request transcription: {e}")
        raise TranscriptionError(f"Transcription request failed: {str(e)}")


def poll_transcription_status(transcript_id, max_wait_time=300, poll_interval=2):
    """Poll AssemblyAI for transcription completion"""
    start_time = time.time()
    status_url = f"{TRANSCRIPT_ENDPOINT}/{transcript_id}"
    
    while time.time() - start_time < max_wait_time:
        try:
            response = requests.get(status_url, headers=ASSEMBLYAI_HEADERS, timeout=30)
            response.raise_for_status()
            status_data = response.json()
            
            status = status_data.get('status')
            
            if status == 'completed':
                return status_data.get('text', '').strip()
            elif status == 'error':
                error_msg = status_data.get('error', 'Unknown transcription error')
                raise TranscriptionError(f"Transcription failed: {error_msg}")
            elif status in ['queued', 'processing']:
                logger.info(f"Transcription status: {status}")
                time.sleep(poll_interval)
            else:
                logger.warning(f"Unknown status: {status}")
                time.sleep(poll_interval)
                
        except requests.RequestException as e:
            logger.error(f"Error polling transcription status: {e}")
            raise TranscriptionError(f"Status polling failed: {str(e)}")
    
    raise TranscriptionError("Transcription timeout - process took too long")


def analyze_mood_with_gemini(text: str) -> str:
    """Analyze mood and emotional tone using Google Gemini AI"""
    if not text or not text.strip():
        return "relaxed"
    
    gemini_key = os.getenv("GEMINI_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={gemini_key}"
            prompt = (
                "You are an expert musical psychologist and AI DJ. "
                "Analyze the emotional sentiment, tone, and feeling of this spoken transcription. "
                "Convert it into the best 2 to 4 word musical genre or vibe search query for Spotify "
                "(e.g., 'heartbreaking sad ballads', 'energetic gym trap', 'late night r&b slow jams', 'euphoric pop dance', 'peaceful ambient chill'). "
                "Output ONLY the search query text with no explanation or quotes.\n\n"
                f"Transcript: \"{text}\""
            )
            payload = {"contents": [{"parts": [{"text": prompt}]}]}
            res = requests.post(url, json=payload, timeout=10)
            if res.status_code == 200:
                data = res.json()
                candidates = data.get("candidates", [])
                if candidates:
                    text_out = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "").strip()
                    if text_out:
                        cleaned = text_out.replace('"', '').replace("'", "").replace('\n', ' ').strip()
                        logger.info(f"Gemini voice analysis: '{text}' -> '{cleaned}'")
                        return cleaned
        except Exception as e:
            logger.warning(f"Gemini voice mood analysis error: {e}")

    t = text.lower()
    if any(w in t for w in ["cry", "sad", "die", "building", "tears", "lonely", "hurt", "grief", "heartbreak", "down", "depressed"]):
        return "sad acoustic heartbreak"
    if any(w in t for w in ["hype", "pump", "workout", "gym", "rage", "party", "run", "fast", "trap"]):
        return "energetic trap hype"
    if any(w in t for w in ["relax", "chill", "coffee", "calm", "peace", "rest", "sleep"]):
        return "calm ambient chill"
    if any(w in t for w in ["happy", "joy", "smile", "great", "awesome", "celebrate", "dance", "good"]):
        return "feel good happy pop"

    return text


@tran.route("/analyze-voice", methods=["POST"])
def analyze_voice_mood():
    """Main endpoint to transcribe audio with AssemblyAI and analyze emotional tone with Gemini"""
    
    if "audio" not in request.files:
        return jsonify({
            "error": "No audio file provided",
            "message": "Please upload an audio file with key 'audio'"
        }), 400
    
    audio_file = request.files["audio"]
    
    if audio_file.filename == '':
        return jsonify({
            "error": "Empty audio file",
            "message": "Please provide a valid audio file"
        }), 400
    
    language = request.form.get('language', 'en')
    
    try:
        audio_data = audio_file.read()
        
        if len(audio_data) == 0:
            return jsonify({
                "error": "Empty audio file",
                "message": "Audio file contains no data"
            }), 400
        
        logger.info(f"Processing audio file: {audio_file.filename} ({len(audio_data)} bytes)")
        
        # Step 1: Upload audio to AssemblyAI
        upload_url = upload_audio_file(audio_data)
        logger.info("Audio uploaded successfully")
        
        # Step 2: Request transcription
        transcript_id = request_transcription(upload_url, language)
        logger.info(f"Transcription requested with ID: {transcript_id}")
        
        # Step 3: Poll for completion
        transcription = poll_transcription_status(transcript_id)
        logger.info(f"Transcription completed: '{transcription}'")
        
        # Step 4: Analyze emotion and translate into music vibe via Gemini AI
        detected_mood = analyze_mood_with_gemini(transcription)
        
        return jsonify({
            "success": True,
            "transcription": transcription,
            "mood": detected_mood,
            "audio_size": len(audio_data)
        }), 200
        
    except TranscriptionError as e:
        logger.error(f"Transcription error: {e}")
        return jsonify({
            "error": "Transcription failed",
            "message": str(e)
        }), 500
        
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return jsonify({
            "error": "Internal server error",
            "message": "An unexpected error occurred during processing"
        }), 500