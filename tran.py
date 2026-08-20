from flask import Blueprint, request, jsonify
import os
import requests
import time
from openai import OpenAI
from dotenv import load_dotenv
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Create blueprint
tran = Blueprint("tran", __name__)

# Initialize OpenAI client
openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# AssemblyAI configuration
ASSEMBLYAI_API_KEY = os.getenv("ASSEMBLYAI_API_KEY")
ASSEMBLYAI_BASE_URL = "https://api.assemblyai.com/v2"
UPLOAD_ENDPOINT = f"{ASSEMBLYAI_BASE_URL}/upload"
TRANSCRIPT_ENDPOINT = f"{ASSEMBLYAI_BASE_URL}/transcript"

# Request headers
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


class MoodAnalysisError(Exception):
    """Custom exception for mood analysis errors"""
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


def analyze_mood(text):
    """Analyze mood from transcribed text using OpenAI with graceful local classifier fallback"""
    if not text or text.strip() == '':
        return "relaxed"
    
    t = text.lower()
    keywords = {
        "happy": ["happy", "joy", "great", "awesome", "cheerful", "sunny", "celebrate", "fun", "glad", "smile", "upbeat", "good"],
        "energetic": ["energetic", "hype", "pumped", "workout", "gym", "run", "fast", "party", "dance", "electronic", "rage", "power"],
        "calm": ["calm", "peace", "peaceful", "quiet", "serene", "meditation", "soothing", "soft", "gentle", "chill"],
        "relaxed": ["relax", "chill", "coffee", "cozy", "easy", "evening", "slow", "rest", "unwind", "mellow"],
        "sad": ["sad", "depressed", "cry", "tears", "lonely", "down", "heartbreak", "miss", "grief", "gloomy", "melancholy"],
        "stressed": ["stress", "anxious", "overwhelmed", "deadline", "busy", "pressure", "tired", "exhausted", "burnout"],
        "confident": ["confident", "boss", "unstoppable", "strong", "win", "success", "ambitious", "proud"],
        "romantic": ["love", "romance", "crush", "date", "sweetheart", "kiss", "passion", "sensual", "heart"],
        "focus": ["focus", "study", "code", "work", "read", "concentrate", "lofi", "ambient", "brain"],
        "nostalgic": ["nostalgia", "memories", "throwback", "retro", "old times", "vintage", "childhood"]
    }
    
    system_prompt = """You are an expert mood analyzer. Analyze the emotional tone and sentiment of the given text.
    
    Respond with exactly ONE word from this list:
    happy, sad, angry, excited, calm, anxious, stressed, relaxed, energetic, tired, confused, confident, frustrated, hopeful, disappointed, grateful, worried, content, overwhelmed, peaceful
    
    If the text is unclear or neutral, respond with 'relaxed'."""
    
    user_prompt = f"Analyze the mood of this text: '{text}'"
    
    if openai_client:
        try:
            response = openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=20,
                temperature=0.3
            )
            
            mood = response.choices[0].message.content.strip().lower()
            logger.info(f"Detected mood via OpenAI: {mood}")
            return mood
            
        except Exception as e:
            logger.warning(f"OpenAI mood analysis failed ({e}). Using local classifier fallback.")
    
    # Local fallback
    for m, words in keywords.items():
        if any(w in t for w in words):
            logger.info(f"Detected mood via local classifier: {m}")
            return m
            
    return "relaxed"



@tran.route("/analyze-voice", methods=["POST"])
def analyze_voice_mood():
    """Main endpoint to transcribe audio and analyze mood"""
    
    # Validate request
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
    
    # Get optional parameters
    language = request.form.get('language', 'en')
    
    try:
        # Read audio data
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
        logger.info(f"Transcription completed: {transcription[:100]}...")
        
        # Step 4: Analyze mood
        mood = analyze_mood(transcription)
        
        # Return results
        return jsonify({
            "success": True,
            "transcription": transcription,
            "mood": mood,
            "language": language,
            "audio_length_bytes": len(audio_data)
        }), 200
        
    except TranscriptionError as e:
        logger.error(f"Transcription error: {e}")
        return jsonify({
            "error": "Transcription failed",
            "message": str(e)
        }), 500
        
    except MoodAnalysisError as e:
        logger.error(f"Mood analysis error: {e}")
        return jsonify({
            "error": "Mood analysis failed",
            "message": str(e),
            "transcription": transcription if 'transcription' in locals() else None
        }), 500
        
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return jsonify({
            "error": "Internal server error",
            "message": "An unexpected error occurred"
        }), 500


@tran.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint"""
    required_env_vars = ["OPENAI_API_KEY", "ASSEMBLYAI_API_KEY"]
    missing_vars = [var for var in required_env_vars if not os.getenv(var)]
    
    if missing_vars:
        return jsonify({
            "status": "unhealthy",
            "missing_environment_variables": missing_vars
        }), 500
    
    return jsonify({
        "status": "healthy",
        "service": "Voice Mood Analysis API",
        "endpoints": {
            "POST /analyze-voice": "Upload audio file and get transcription + mood",
            "GET /health": "Check service health"
        }
    }), 200


# Usage example:
"""
To use this API:

1. Start your Flask app with this blueprint registered
2. Send POST request to /analyze-voice with:
   - Form data containing 'audio' file
   - Optional 'language' parameter (default: 'en')

Example curl command:
curl -X POST http://localhost:5000/analyze-voice \
  -F "audio=@recording.wav" \
  -F "language=en"

Response:
{
  "success": true,
  "transcription": "I'm feeling really happy today!",
  "mood": "happy",
  "language": "en",
  "audio_length_bytes": 48000
}
"""