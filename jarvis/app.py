import os
import json
import time
import datetime
import platform
import urllib.request
import urllib.parse
import html
import subprocess
import webbrowser
from flask import Flask, jsonify, request, send_from_directory, Response
from flask_cors import CORS
import psutil
from dotenv import load_dotenv
import google.generativeai as genai
from personality_manager import GET_PERSONALITY_PROMPT
import threading

# OS Automation and Screen Control
try:
    import pyautogui
    pyautogui.FAILSAFE = True
    HAS_PYAUTOGUI = True
except ImportError:
    HAS_PYAUTOGUI = False
    print("[WARNING] PyAutoGUI is not installed on this system. Screen controls disabled.")

try:
    import cv2
    HAS_OPENCV = True
except ImportError:
    HAS_OPENCV = False
    print("[WARNING] OpenCV-Python is not installed. Webcam filters disabled.")

try:
    from PIL import Image
    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False
    print("[WARNING] Pillow is not installed. Screenshot capture disabled.")

try:
    import pyperclip
    HAS_PYPERCLIP = True
except ImportError:
    HAS_PYPERCLIP = False
    print("[WARNING] Pyperclip is not installed. Clipboard sync disabled.")

try:
    import keyboard
    HAS_KEYBOARD = True
except ImportError:
    HAS_KEYBOARD = False
    print("[WARNING] keyboard library not installed.")

try:
    import mouse
    HAS_MOUSE = True
except ImportError:
    HAS_MOUSE = False
    print("[WARNING] mouse library not installed.")

try:
    import pygetwindow as gw
    HAS_PYGETWINDOW = True
except ImportError:
    HAS_PYGETWINDOW = False
    print("[WARNING] pygetwindow library not installed.")

try:
    import pytesseract
    HAS_PYTESSERACT = True
except ImportError:
    HAS_PYTESSERACT = False
    print("[WARNING] pytesseract library not installed.")

# Screen Recording Global State
IS_RECORDING = False
RECORDING_THREAD = None
RECORDING_FILENAME = ""

# Load environment variables
load_dotenv()

app = Flask(__name__, static_folder='static', static_url_path='')
CORS(app)  # Enable Cross-Origin Resource Sharing

# Ensure database directory exists
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
os.makedirs(DATA_DIR, exist_ok=True)

NOTES_FILE = os.path.join(DATA_DIR, 'notes.json')
REMINDERS_FILE = os.path.join(DATA_DIR, 'reminders.json')
SCREENSHOTS_DIR = os.path.join(app.static_folder, 'data', 'screenshots')
os.makedirs(SCREENSHOTS_DIR, exist_ok=True)

# Sane configuration parameters
PREFERRED_MODELS = [
    'gemini-2.5-flash',
    'gemini-1.5-flash',
    'gemini-1.5-pro'
]

# Helper to read/write JSON files safely
def load_json_file(filepath, default_value):
    if not os.path.exists(filepath):
        with open(filepath, 'w') as f:
            json.dump(default_value, f, indent=4)
        return default_value
    try:
        with open(filepath, 'r') as f:
            return json.load(f)
    except Exception:
        return default_value

def save_json_file(filepath, data):
    try:
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=4)
        return True
    except Exception as e:
        print(f"Error saving to {filepath}: {e}")
        return False

# ==========================================
# SECURITY & VALIDATION HELPERS
# ==========================================
def sanitize_string(text, max_len=1000):
    if not isinstance(text, str):
        return ""
    text = text.strip()[:max_len]
    return html.escape(text)

def validate_datetime(time_str):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.datetime.strptime(time_str.strip(), fmt)
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    raise ValueError("Invalid datetime format. Use YYYY-MM-DD HH:MM:SS")

# ==========================================
# LANGUAGE DETECTION HEURISTICS
# ==========================================
def detect_language_by_charset(text, user_pref='auto'):
    """
    Analyzes character ranges and language stop words to guess the active language.
    """
    if user_pref != 'auto':
        return user_pref
        
    text_lower = text.lower()
    
    # Check Unicode blocks first
    if any('\u0c00' <= c <= '\u0c7f' for c in text): return 'te-IN'
    if any('\u0900' <= c <= '\u097f' for c in text): return 'hi-IN'
    if any('\u0b80' <= c <= '\u0bff' for c in text): return 'ta-IN'
    if any('\u0c80' <= c <= '\u0cff' for c in text): return 'kn-IN'
    if any('\u0d00' <= c <= '\u0d7f' for c in text): return 'ml-IN'
    if any('\u0980' <= c <= '\u09ff' for c in text): return 'bn-IN'
    if any('\u0a80' <= c <= '\u0aff' for c in text): return 'gu-IN'
    if any('\u0a00' <= c <= '\u0a7f' for c in text): return 'pa-IN'
    if any('\u0d80' <= c <= '\u0dff' for c in text): return 'si-LK'
    if any('\u0e00' <= c <= '\u0e7f' for c in text): return 'th-TH'
    if any('\u0590' <= c <= '\u05ff' for c in text): return 'he-IL'
    if any('\u0370' <= c <= '\u03ff' for c in text): return 'el-GR'
    if any('\uac00' <= c <= '\ud7af' for c in text): return 'ko-KR'
    if any('\u3040' <= c <= '\u30ff' for c in text) or any('\u31f0' <= c <= '\u31ff' for c in text): return 'ja-JP'
    if any('\u4e00' <= c <= '\u9fff' for c in text):
        if any(c in text for c in ['體', '國', '華', '區', '會', '開', '萬', '電', '畫', '雙', '樂']):
            return 'zh-TW'
        return 'zh-CN'
        
    if any('\u0600' <= c <= '\u06ff' for c in text):
        if any(c in text for c in ['ہے', 'تھا', 'ہو', 'نہیں', 'کیا', 'میں']):
            return 'ur-PK'
        if any(c in text for c in ['است', 'یک', 'این', 'بود', 'که', 'به']):
            return 'fa-IR'
        return 'ar-SA'
        
    if any('\u0400' <= c <= '\u04ff' for c in text):
        if any(c in text_lower for c in ['і', 'ї', 'є', 'ґ']):
            return 'uk-UA'
        if any(c in text_lower for c in ['ъ', 'щ', 'днес', 'за']):
            return 'bg-BG'
        return 'ru-RU'

    if any('\u1ea0' <= c <= '\u1ef9' for c in text) or 'đ' in text_lower:
        return 'vi-VN'

    # Latin script stop words matches
    words = set(text_lower.split())
    
    if words & {'el', 'la', 'los', 'las', 'con', 'para', 'por', 'hola', 'este', 'esta', 'gracias'}:
        if 'ahorita' in text_lower or 'ustedes' in text_lower:
            return 'es-MX'
        return 'es-ES'
        
    if words & {'le', 'la', 'les', 'dans', 'pour', 'avec', 'bonjour', 'oui', 'merci', 'est'}:
        return 'fr-FR'
        
    if words & {'der', 'die', 'das', 'und', 'ist', 'in', 'zu', 'mit', 'von', 'hallo', 'danke'}:
        return 'de-DE'
        
    if words & {'com', 'para', 'por', 'olá', 'bom', 'sim', 'obrigado', 'obrigada'}:
        if 'legal' in text_lower or 'você' in text_lower:
            return 'pt-BR'
        return 'pt-PT'
        
    if words & {'il', 'i', 'gli', 'le', 'con', 'per', 'ciao', 'grazie', 'questo'}:
        return 'it-IT'
        
    if words & {'bir', 've', 'bu', 'da', 'de', 'için', 'ile', 'merhaba', 'teşekkür'}:
        return 'tr-TR'
        
    if words & {'de', 'het', 'een', 'en', 'is', 'in', 'van', 'met', 'voor', 'hallo'}:
        return 'nl-NL'
        
    if words & {'w', 'na', 'z', 'do', 'że', 'to', 'się', 'jest', 'dziękuję'}:
        return 'pl-PL'
        
    if words & {'och', 'att', 'en', 'ett', 'i', 'på', 'med', 'hej', 'tack'}:
        return 'sv-SE'
        
    if words & {'og', 'at', 'en', 'et', 'i', 'på', 'med', 'tak', 'takk'}:
        if 'takk' in text_lower:
            return 'no-NO'
        return 'da-DK'
        
    if words & {'ja', 'se', 'on', 'ei', 'mutta', 'hei', 'kiitos'}:
        return 'fi-FI'
        
    if words & {'dan', 'yang', 'di', 'ke', 'dari', 'dengan', 'halo', 'terima', 'kasih'}:
        if 'saya' in text_lower or 'kamu' in text_lower:
            return 'id-ID'
        return 'ms-MY'

    if words & {'je', 'a', 'v', 'na', 'do', 'se', 'ahoj', 'děkuji'}: return 'cs-CZ'
    if words & {'és', 'a', 'az', 'egy', 'hogy', 'szia', 'köszönöm'}: return 'hu-HU'
    if words & {'și', 'o', 'un', 'este', 'cu', 'pentru', 'bună', 'mulțumesc'}: return 'ro-RO'
    if words & {'je', 'a', 'v', 'na', 'do', 'sa', 'ahoj', 'ďakujem'}: return 'sk-SK'
    if words & {'i', 'u', 'na', 'za', 'da', 'je', 'hvala'}: return 'hr-HR'
    if words & {'ir', 'su', 'į', 'kad', 'yra', 'labas', 'ačiū'}: return 'lt-LT'
    if words & {'un', 'uz', 'ar', 'kad', 'ir', 'sveiki', 'paldies'}: return 'lv-LV'
    if words & {'ja', 'et', 'on', 'kus', 'tere', 'tänan'}: return 'et-EE'
    if words & {'in', 'je', 'na', 'za', 'da', 'hvala'}: return 'sl-SI'

    return 'en-US'

# ==========================================
# GEMINI ROBUST INITIALIZATION & FALLBACK ENGINE
# ==========================================
def explain_gemini_error(err):
    err_str = str(err).lower()
    
    try:
        from google.api_core.exceptions import InvalidArgument, ResourceExhausted, PermissionDenied, DeadlineExceeded, ServiceUnavailable
        if isinstance(err, InvalidArgument):
            return "API_KEY_INVALID", "The provided Gemini API key appears to be invalid or malformed."
        elif isinstance(err, ResourceExhausted):
            return "QUOTA_EXCEEDED", "Gemini API quota has been exceeded. Please wait a moment before trying again."
        elif isinstance(err, PermissionDenied):
            return "PERMISSION_DENIED", "Access to the Gemini API is blocked or denied."
        elif isinstance(err, DeadlineExceeded):
            return "TIMEOUT", "The request to the Gemini API server timed out."
        elif isinstance(err, ServiceUnavailable):
            return "SERVICE_UNAVAILABLE", "Google Generative AI service is currently unavailable. Standby."
    except ImportError:
        pass
        
    if "api key not valid" in err_str or "api_key_invalid" in err_str or "invalid api key" in err_str or "400" in err_str:
        return "API_KEY_INVALID", "The provided Gemini API key appears to be invalid or malformed."
    elif "quota" in err_str or "resource_exhausted" in err_str or "429" in err_str:
        return "QUOTA_EXCEEDED", "Gemini API quota has been exceeded. Please wait a moment before trying again."
    elif "permission" in err_str or "blocked" in err_str or "403" in err_str:
        return "PERMISSION_DENIED", "Access to the Gemini API is blocked or denied."
    elif "timeout" in err_str or "deadline" in err_str or "deadline exceeded" in err_str:
        return "TIMEOUT", "The request to the Gemini API server timed out."
    elif "connection" in err_str or "network" in err_str or "failed to resolve" in err_str or "service unavailable" in err_str or "503" in err_str:
        return "NETWORK_FAILURE", "Network failure detected. Unable to establish secure uplink with Gemini servers."
    elif "model not found" in err_str or "404" in err_str:
        return "MODEL_NOT_FOUND", "The requested Generative AI model could not be located or is unsupported."
    else:
        return "UNKNOWN_ERROR", f"An unexpected system telemetry fault occurred: {str(err)}"

CACHED_AVAILABLE_MODELS = []

def call_gemini_with_fallback(api_key, contents, sys_instruction):
    global CACHED_AVAILABLE_MODELS
    genai.configure(api_key=api_key)
    
    # Fast-path: instantly try the most preferred model first to bypass list_models latency (saving 500-1500ms)
    fast_model = f"models/{PREFERRED_MODELS[0]}"
    try:
        print(f"[JARVIS CORE] Fast-path request to neural processor: {fast_model}...")
        model = genai.GenerativeModel(
            model_name=fast_model,
            system_instruction=sys_instruction
        )
        response = model.generate_content(
            contents,
            generation_config={"temperature": 0.7, "top_p": 0.95, "max_output_tokens": 1000}
        )
        return response.text, fast_model
    except Exception as fast_err:
        print(f"[JARVIS WARNING] Fast-path failed for {fast_model}: {fast_err}. Triggering fallback queue...")
        
    # Falling back: load or probe available models (cached dynamically)
    available_models = CACHED_AVAILABLE_MODELS
    api_error = None
    if not available_models:
        try:
            available_models = [m.name for m in genai.list_models() if 'generateContent' in m.supported_generation_methods]
            CACHED_AVAILABLE_MODELS = available_models
        except Exception as e:
            api_error = e
            print(f"[GEMINI PROBE FAILED] {e}")

    fallback_queue = []
    
    for pref in PREFERRED_MODELS:
        clean_pref = pref.replace('models/', '')
        found = False
        for av in available_models:
            if clean_pref in av:
                fallback_queue.append(av)
                found = True
                break
        if not found:
            fallback_queue.append(f"models/{clean_pref}")
            
    for av in available_models:
        if av not in fallback_queue:
            fallback_queue.append(av)
            
    if not fallback_queue:
        fallback_queue = [f"models/{pref}" for pref in PREFERRED_MODELS]
        
    last_err = api_error or Exception("No models initialized in central register.")
    
    # Try models sequentially in fallback queue (skipping the first one if already failed)
    for model_name in fallback_queue:
        if model_name == fast_model:
            continue
        try:
            print(f"[JARVIS CORE] Accessing neural processor model fallback: {model_name}...")
            model = genai.GenerativeModel(
                model_name=model_name,
                system_instruction=sys_instruction
            )
            response = model.generate_content(
                contents,
                generation_config={"temperature": 0.7, "top_p": 0.95, "max_output_tokens": 1000}
            )
            return response.text, model_name
        except Exception as err:
            last_err = err
            print(f"[JARVIS WARNING] Model {model_name} failed: {err}")
            continue
            
    raise last_err

# ==========================================
# 1. CORE SERVING ENDPOINT
# ==========================================
@app.route('/')
def serve_index():
    return app.send_static_file('index.html')

# ==========================================
# 2. SYSTEM DIAGNOSTICS ENDPOINT
# ==========================================
# Track network bytes and timestamps for throughput metrics
LAST_NET_STATS = {
    "bytes_sent": 0,
    "bytes_recv": 0,
    "timestamp": 0.0
}

@app.route('/api/system', methods=['GET'])
def get_system_status():
    try:
        cpu_percent = psutil.cpu_percent(interval=0.1)
        cpu_count = psutil.cpu_count(logical=True)
        
        virtual_memory = psutil.virtual_memory()
        ram_total_gb = round(virtual_memory.total / (1024 ** 3), 2)
        ram_used_gb = round(virtual_memory.used / (1024 ** 3), 2)
        ram_percent = virtual_memory.percent
        
        disk_usage = psutil.disk_usage('/')
        disk_total_gb = round(disk_usage.total / (1024 ** 3), 2)
        disk_used_gb = round(disk_usage.used / (1024 ** 3), 2)
        disk_percent = disk_usage.percent
        
        os_platform = platform.system()
        os_release = platform.release()
        os_architecture = platform.machine()
        
        boot_time_timestamp = psutil.boot_time()
        uptime_seconds = time.time() - boot_time_timestamp
        
        uptime_hours = int(uptime_seconds // 3600)
        uptime_minutes = int((uptime_seconds % 3600) // 60)
        uptime_str = f"{uptime_hours}h {uptime_minutes}m"
        if uptime_hours == 0:
            uptime_str = f"{uptime_minutes}m"
            
        # Compute network I/O throughput
        global LAST_NET_STATS
        now = time.time()
        net_io = psutil.net_io_counters()
        bytes_sent = net_io.bytes_sent
        bytes_recv = net_io.bytes_recv
        
        sent_speed_kb = 0.0
        recv_speed_kb = 0.0
        
        if LAST_NET_STATS["timestamp"] > 0:
            duration = now - LAST_NET_STATS["timestamp"]
            if duration > 0:
                sent_speed_kb = round(((bytes_sent - LAST_NET_STATS["bytes_sent"]) / 1024) / duration, 1)
                recv_speed_kb = round(((bytes_recv - LAST_NET_STATS["bytes_recv"]) / 1024) / duration, 1)
                
        LAST_NET_STATS["bytes_sent"] = bytes_sent
        LAST_NET_STATS["bytes_recv"] = bytes_recv
        LAST_NET_STATS["timestamp"] = now
 
        return jsonify({
            "status": "success",
            "data": {
                "cpu": {
                    "percent": cpu_percent,
                    "cores": cpu_count
                },
                "ram": {
                    "total": ram_total_gb,
                    "used": ram_used_gb,
                    "percent": ram_percent
                },
                "disk": {
                    "total": disk_total_gb,
                    "used": disk_used_gb,
                    "percent": disk_percent
                },
                "network": {
                    "sent_kb": sent_speed_kb,
                    "recv_kb": recv_speed_kb
                },
                "os": {
                    "platform": os_platform,
                    "release": os_release,
                    "architecture": os_architecture
                },
                "uptime": uptime_str,
                "timestamp": datetime.datetime.now().isoformat()
            }
        }), 200
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Failed to retrieve system status: {str(e)}"
        }), 500

# ==========================================
# DIAGNOSTICS: LIST MODELS ENDPOINT
# ==========================================
@app.route('/api/models', methods=['GET'])
def list_supported_models():
    try:
        client_key = request.headers.get('X-Gemini-Key', '').strip()
        api_key = client_key if client_key else os.getenv('GEMINI_API_KEY', '').strip()
        
        if not api_key:
            return jsonify({"status": "error", "message": "GEMINI_API_KEY is not configured on this system."}), 400
        
        genai.configure(api_key=api_key)
        models = []
        for m in genai.list_models():
            models.append({
                "name": m.name,
                "supported_methods": m.supported_generation_methods,
                "description": m.description
            })
        return jsonify({"status": "success", "models": models}), 200
    except Exception as e:
        err_code, err_msg = explain_gemini_error(e)
        return jsonify({
            "status": "error",
            "code": err_code,
            "message": err_msg,
            "details": str(e)
        }), 500

# ==========================================
# DIAGNOSTICS: HEALTH STATUS ENDPOINT
# ==========================================
@app.route('/api/health', methods=['GET'])
def get_system_health():
    api_key = os.getenv('GEMINI_API_KEY', '').strip()
    
    notes_ok = False
    reminders_ok = False
    try:
        load_json_file(NOTES_FILE, [])
        notes_ok = True
    except Exception:
        pass
        
    try:
        load_json_file(REMINDERS_FILE, [])
        reminders_ok = True
    except Exception:
        pass
        
    gemini_status = "unconfigured"
    gemini_model_probe = None
    if api_key:
        gemini_status = "configured"
        try:
            genai.configure(api_key=api_key)
            probe_list = list(genai.list_models())
            if probe_list:
                gemini_status = "connected"
                text_models = [m.name for m in probe_list if 'generateContent' in m.supported_generation_methods]
                if text_models:
                    gemini_model_probe = text_models[0]
        except Exception as e:
            gemini_status = f"error: {str(e)}"

    return jsonify({
        "status": "healthy",
        "system": {
            "platform": platform.system(),
            "cpu_cores": psutil.cpu_count(logical=True),
            "ram_used_percent": psutil.virtual_memory().percent,
            "timestamp": datetime.datetime.now().isoformat()
        },
        "databases": {
            "notes_sector": "active" if notes_ok else "offline",
            "reminders_sector": "active" if reminders_ok else "offline"
        },
        "gemini_telemetry": {
            "status": gemini_status,
            "detected_key": bool(api_key),
            "probe_active_model": gemini_model_probe
        }
    }), 200

# ==========================================
# 3. WEATHER ENDPOINT
# ==========================================
@app.route('/api/weather', methods=['GET'])
def get_weather():
    location = sanitize_string(request.args.get('location', 'Mumbai'), max_len=100)
    api_key = os.getenv('WEATHER_API_KEY', '').strip()
    
    if not api_key:
        loc_hash = sum(ord(c) for c in location)
        current_hour = datetime.datetime.now().hour
        
        temp_base = 24 if "london" in location.lower() or "paris" in location.lower() or "new york" in location.lower() else 31
        temp_variation = (loc_hash % 6) + (3 * math_sin_hour(current_hour))
        temp = round(temp_base + temp_variation, 1)
        humidity = 55 + (loc_hash % 20)
        wind_speed = round(3.5 + (loc_hash % 8) / 2.0, 1)
        
        conditions = ["Clear Sky", "Scattered Clouds", "Passing Showers", "Overcast", "Hazy", "Gentle Breeze"]
        condition = conditions[loc_hash % len(conditions)]
        
        return jsonify({
            "status": "success",
            "source": "fallback_simulation",
            "data": {
                "location": location,
                "temp": temp,
                "humidity": humidity,
                "wind_speed": wind_speed,
                "condition": condition,
                "icon": "01d" if "clear" in condition.lower() else "03d"
            }
        }), 200

    try:
        encoded_location = urllib.parse.quote(location)
        url = f"http://api.openweathermap.org/data/2.5/weather?q={encoded_location}&appid={api_key}&units=metric"
        
        with urllib.request.urlopen(url, timeout=5) as response:
            result = json.loads(response.read().decode())
            
        return jsonify({
            "status": "success",
            "source": "openweathermap",
            "data": {
                "location": result.get("name", location),
                "temp": result["main"]["temp"],
                "humidity": result["main"]["humidity"],
                "wind_speed": result["wind"]["speed"],
                "condition": result["weather"][0]["description"].title(),
                "icon": result["weather"][0]["icon"]
            }
        }), 200
    except Exception as e:
        return jsonify({
            "status": "success",
            "source": "api_failure_fallback",
            "data": {
                "location": location,
                "temp": 28.0,
                "humidity": 60,
                "wind_speed": 4.2,
                "condition": "Partly Cloudy",
                "icon": "02d"
            }
        }), 200

def math_sin_hour(hour):
    import math
    return math.sin((hour - 8) * 2 * math.pi / 24)

# ==========================================
# 4. NOTES MANAGEMENT
# ==========================================
@app.route('/api/notes', methods=['GET'])
def get_notes():
    notes = load_json_file(NOTES_FILE, [])
    return jsonify({"status": "success", "data": notes}), 200

@app.route('/api/notes', methods=['POST'])
def add_note():
    try:
        data = request.json or {}
        title = sanitize_string(data.get('title', 'Untitled Note'), max_len=100)
        content = sanitize_string(data.get('content', ''), max_len=5000)
        
        if not content:
            return jsonify({"status": "error", "message": "Content cannot be empty"}), 400
            
        notes = load_json_file(NOTES_FILE, [])
        
        new_note = {
            "id": int(time.time() * 1000),
            "title": title,
            "content": content,
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        notes.insert(0, new_note)
        save_json_file(NOTES_FILE, notes)
        
        return jsonify({"status": "success", "data": new_note}), 201
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/notes/<int:note_id>', methods=['DELETE'])
def delete_note(note_id):
    try:
        notes = load_json_file(NOTES_FILE, [])
        initial_length = len(notes)
        notes = [note for note in notes if note["id"] != note_id]
        
        if len(notes) == initial_length:
            return jsonify({"status": "error", "message": "Note not found"}), 404
            
        save_json_file(NOTES_FILE, notes)
        return jsonify({"status": "success", "message": "Note deleted successfully"}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# ==========================================
# 5. REMINDERS MANAGEMENT
# ==========================================
@app.route('/api/reminders', methods=['GET'])
def get_reminders():
    reminders = load_json_file(REMINDERS_FILE, [])
    return jsonify({"status": "success", "data": reminders}), 200

@app.route('/api/reminders', methods=['POST'])
def add_reminder():
    try:
        data = request.json or {}
        text = sanitize_string(data.get('text', ''), max_len=200)
        raw_time = data.get('time', '').strip()
        
        if not text or not raw_time:
            return jsonify({"status": "error", "message": "Text and Time parameters are required"}), 400
            
        try:
            trigger_time = validate_datetime(raw_time)
        except ValueError as val_err:
            return jsonify({"status": "error", "message": str(val_err)}), 400
            
        reminders = load_json_file(REMINDERS_FILE, [])
        
        new_reminder = {
            "id": int(time.time() * 1000),
            "text": text,
            "time": trigger_time,
            "status": "pending",
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        reminders.insert(0, new_reminder)
        save_json_file(REMINDERS_FILE, reminders)
        
        return jsonify({"status": "success", "data": new_reminder}), 201
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/reminders/<int:reminder_id>', methods=['DELETE'])
def delete_reminder(reminder_id):
    try:
        reminders = load_json_file(REMINDERS_FILE, [])
        initial_length = len(reminders)
        reminders = [r for r in reminders if r["id"] != reminder_id]
        
        if len(reminders) == initial_length:
            return jsonify({"status": "error", "message": "Reminder not found"}), 404
            
        save_json_file(REMINDERS_FILE, reminders)
        return jsonify({"status": "success", "message": "Reminder deleted successfully"}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/reminders/<int:reminder_id>/complete', methods=['POST'])
def complete_reminder(reminder_id):
    try:
        reminders = load_json_file(REMINDERS_FILE, [])
        found = False
        for r in reminders:
            if r["id"] == reminder_id:
                r["status"] = "completed"
                found = True
                break
                
        if not found:
            return jsonify({"status": "error", "message": "Reminder not found"}), 404
            
        save_json_file(REMINDERS_FILE, reminders)
        return jsonify({"status": "success", "message": "Reminder marked as completed"}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# ==========================================
# 5.B. SANDBOXED FILE OPERATIONS
# ==========================================
SANDBOX_DIR = os.path.join(DATA_DIR, 'sandbox')
os.makedirs(SANDBOX_DIR, exist_ok=True)

def is_safe_path(base_dir, path, follow_symlinks=True):
    if follow_symlinks:
        matchpath = os.path.realpath(path)
    else:
        matchpath = os.path.abspath(path)
    return base_dir == os.path.commonpath((base_dir, matchpath))

@app.route('/api/files', methods=['GET', 'POST'])
def manage_sandbox_files():
    try:
        if request.method == 'GET':
            files_list = []
            for item in os.listdir(SANDBOX_DIR):
                item_path = os.path.join(SANDBOX_DIR, item)
                if os.path.isfile(item_path):
                    files_list.append({
                        "name": item,
                        "size": os.path.getsize(item_path),
                        "modified": time.ctime(os.path.getmtime(item_path))
                    })
            return jsonify({"status": "success", "data": files_list}), 200

        elif request.method == 'POST':
            data = request.json or {}
            action = data.get('action', '').strip().lower()
            filename = data.get('filename', '').strip()
            content = data.get('content', '')

            if not filename:
                return jsonify({"status": "error", "message": "Filename parameter is required"}), 400

            target_path = os.path.join(SANDBOX_DIR, filename)
            if not is_safe_path(SANDBOX_DIR, target_path):
                return jsonify({"status": "error", "message": "Access Denied: Path is outside sandbox"}), 403

            if action == 'write':
                with open(target_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                return jsonify({"status": "success", "message": f"Successfully wrote file: {filename}"}), 201

            elif action == 'read':
                if not os.path.exists(target_path):
                    return jsonify({"status": "error", "message": "File not found"}), 404
                with open(target_path, 'r', encoding='utf-8') as f:
                    file_content = f.read()
                return jsonify({"status": "success", "data": file_content}), 200

            elif action == 'delete':
                if not os.path.exists(target_path):
                    return jsonify({"status": "error", "message": "File not found"}), 404
                os.remove(target_path)
                return jsonify({"status": "success", "message": f"Successfully deleted file: {filename}"}), 200
            else:
                return jsonify({"status": "error", "message": f"Unsupported sandbox action: {action}"}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# ==========================================
# 5.C. OS AUTOMATION & SCREEN CONTROL
# ==========================================
# ==========================================
# 5.D. SCREEN SHARING STREAM ENDPOINT
# ==========================================
@app.route('/api/screen/stream')
def screen_stream():
    def gen():
        while True:
            if HAS_PYAUTOGUI and HAS_PILLOW:
                try:
                    img = pyautogui.screenshot()
                    img.thumbnail((800, 600))
                    import io
                    img_io = io.BytesIO()
                    img.save(img_io, 'JPEG', quality=50)
                    img_io.seek(0)
                    frame = img_io.read()
                    yield (b'--frame\r\n'
                           b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
                except Exception as stream_err:
                    print(f"[JARVIS SCREEN STREAM ERROR] {stream_err}")
                    time.sleep(0.5)
            else:
                time.sleep(0.5)
            time.sleep(0.1)  # ~10 FPS
    return Response(gen(), mimetype='multipart/x-mixed-replace; boundary=frame')

RECORDINGS_DIR = os.path.join(app.static_folder, 'data', 'recordings')
os.makedirs(RECORDINGS_DIR, exist_ok=True)

def record_screen_loop(filepath, fps=10.0):
    global IS_RECORDING
    screen_w, screen_h = pyautogui.size()
    fourcc = cv2.VideoWriter_fourcc(*'XVID')
    out = cv2.VideoWriter(filepath, fourcc, fps, (screen_w, screen_h))
    
    frame_delay = 1.0 / fps
    try:
        import numpy as np
        while IS_RECORDING:
            start_time = time.time()
            img = pyautogui.screenshot()
            frame = np.array(img)
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            out.write(frame)
            
            elapsed = time.time() - start_time
            sleep_time = max(0, frame_delay - elapsed)
            time.sleep(sleep_time)
    except Exception as e:
        print(f"[JARVIS RECORD LOOP ERROR] {e}")
    finally:
        out.release()
        print(f"[JARVIS RECORDING] Stopped and released video file: {filepath}")

@app.route('/api/screen/record/start', methods=['POST'])
def start_screen_recording():
    global IS_RECORDING, RECORDING_THREAD, RECORDING_FILENAME
    if not HAS_PYAUTOGUI or not HAS_OPENCV:
        return jsonify({"status": "error", "message": "PyAutoGUI or OpenCV is not installed."}), 501
    
    if IS_RECORDING:
        return jsonify({"status": "error", "message": "Screen recording is already active."}), 400
    
    try:
        IS_RECORDING = True
        record_id = int(time.time())
        RECORDING_FILENAME = f"recording_{record_id}.avi"
        filepath = os.path.join(RECORDINGS_DIR, RECORDING_FILENAME)
        
        RECORDING_THREAD = threading.Thread(target=record_screen_loop, args=(filepath,), daemon=True)
        RECORDING_THREAD.start()
        
        return jsonify({
            "status": "success", 
            "message": "Screen recording started.", 
            "filename": RECORDING_FILENAME
        }), 200
    except Exception as e:
        IS_RECORDING = False
        return jsonify({"status": "error", "message": f"Failed to start recording: {str(e)}"}), 500

@app.route('/api/screen/record/stop', methods=['POST'])
def stop_screen_recording():
    global IS_RECORDING, RECORDING_THREAD, RECORDING_FILENAME
    if not IS_RECORDING:
        return jsonify({"status": "error", "message": "No active screen recording found."}), 400
    
    try:
        IS_RECORDING = False
        if RECORDING_THREAD:
            RECORDING_THREAD.join(timeout=3)
            RECORDING_THREAD = None
        
        relative_url = f"/data/recordings/{RECORDING_FILENAME}"
        return jsonify({
            "status": "success", 
            "message": "Screen recording stopped.", 
            "data": {"url": relative_url, "filename": RECORDING_FILENAME}
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Failed to stop recording: {str(e)}"}), 500

@app.route('/api/screen/ocr', methods=['POST'])
def run_screen_ocr():
    if not HAS_PYAUTOGUI or not HAS_PILLOW:
        return jsonify({"status": "error", "message": "PyAutoGUI or Pillow is not installed."}), 501
    
    if not HAS_PYTESSERACT:
        return jsonify({
            "status": "error", 
            "message": "pytesseract library is not installed."
        }), 501
    
    try:
        tess_candidates = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"
        ]
        for path in tess_candidates:
            if os.path.exists(path):
                pytesseract.pytesseract.tesseract_cmd = path
                break
        
        img = pyautogui.screenshot()
        text = pytesseract.image_to_string(img)
        return jsonify({
            "status": "success", 
            "message": "OCR text extraction completed.", 
            "text": text.strip()
        }), 200
    except Exception as e:
        return jsonify({
            "status": "error", 
            "message": f"OCR failed: {str(e)}. Make sure Tesseract-OCR is installed on host system."
        }), 500

@app.route('/api/system/windows', methods=['GET'])
def list_active_windows():
    if not HAS_PYGETWINDOW:
        return jsonify({"status": "error", "message": "pygetwindow is not installed."}), 501
    try:
        titles = gw.getAllTitles()
        clean_titles = list(set([t.strip() for t in titles if t.strip()]))
        return jsonify({
            "status": "success", 
            "windows": clean_titles
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Failed to detect active windows: {str(e)}"}), 500

# ==========================================
# VISION: FACE SCAN & QR SCAN ENDPOINTS
# ==========================================
@app.route('/api/vision/scan', methods=['POST'])
def vision_scan():
    if not HAS_OPENCV:
        return jsonify({"status": "error", "message": "OpenCV is not available."}), 501
    try:
        import numpy as np
        img_bytes = None
        if 'image' in request.files:
            img_bytes = request.files['image'].read()
        elif request.data:
            img_bytes = request.data
        else:
            return jsonify({"status": "error", "message": "No image data received."}), 400

        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return jsonify({"status": "error", "message": "Failed to decode image."}), 400

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(30, 30))

        detected_faces = []
        boss_face_path = os.path.join(DATA_DIR, 'boss_face.png')
        
        for (x, y, w, h) in faces:
            matched = False
            similarity = 0.0
            if os.path.exists(boss_face_path):
                try:
                    boss_img = cv2.imread(boss_face_path, cv2.IMREAD_GRAYSCALE)
                    if boss_img is not None:
                        detected_face = gray[y:y+h, x:x+w]
                        detected_face_resized = cv2.resize(detected_face, (128, 128))
                        boss_resized = cv2.resize(boss_img, (128, 128))
                        
                        hist1 = cv2.calcHist([boss_resized], [0], None, [256], [0, 256])
                        hist2 = cv2.calcHist([detected_face_resized], [0], None, [256], [0, 256])
                        cv2.normalize(hist1, hist1, 0, 1, cv2.NORM_MINMAX)
                        cv2.normalize(hist2, hist2, 0, 1, cv2.NORM_MINMAX)
                        similarity = float(cv2.compareHist(hist1, hist2, cv2.HISTCMP_CORREL))
                        if similarity > 0.70:
                            matched = True
                except Exception as match_ex:
                    print(f"[JARVIS VISION COMPARE ERROR] {match_ex}")
            
            detected_faces.append({
                "x": int(x),
                "y": int(y),
                "w": int(w),
                "h": int(h),
                "matched": matched,
                "similarity": similarity
            })

        qr_data = None
        try:
            qr_detector = cv2.QRCodeDetector()
            val, points, straight_qrcode = qr_detector.detectAndDecode(img)
            if val:
                qr_data = val
        except Exception as qr_ex:
            print(f"[JARVIS QR SCAN ERROR] {qr_ex}")

        return jsonify({
            "status": "success",
            "faces": detected_faces,
            "qr": qr_data
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Vision scan failed: {str(e)}"}), 500

@app.route('/api/vision/register', methods=['POST'])
def register_face():
    if not HAS_OPENCV:
        return jsonify({"status": "error", "message": "OpenCV is not available."}), 501
    try:
        import numpy as np
        img_bytes = None
        if 'image' in request.files:
            img_bytes = request.files['image'].read()
        elif request.data:
            img_bytes = request.data
            
        if not img_bytes:
            return jsonify({"status": "error", "message": "No image data received."}), 400
            
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return jsonify({"status": "error", "message": "Failed to decode image."}), 400
            
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4)
        
        if len(faces) == 0:
            return jsonify({"status": "error", "message": "No face detected in registration frame."}), 400
            
        largest_face = sorted(faces, key=lambda f: f[2]*f[3], reverse=True)[0]
        x, y, w, h = largest_face
        cropped_face = gray[y:y+h, x:x+w]
        
        boss_face_path = os.path.join(DATA_DIR, 'boss_face.png')
        cv2.imwrite(boss_face_path, cropped_face)
        
        return jsonify({"status": "success", "message": "Face registered successfully as Boss template."}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Registration failed: {str(e)}"}), 500

# ==========================================
# SYSTEM: RUNNING HOST PROCESSES
# ==========================================
@app.route('/api/system/processes', methods=['GET', 'POST'])
def system_processes():
    try:
        if request.method == 'GET':
            processes = []
            for proc in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent']):
                try:
                    pinfo = proc.info
                    if pinfo['name'] and pinfo['pid'] > 0:
                        processes.append({
                            "pid": pinfo['pid'],
                            "name": pinfo['name'],
                            "cpu": round(pinfo['cpu_percent'] or 0.0, 1),
                            "memory": round(pinfo['memory_percent'] or 0.0, 1)
                        })
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    pass
            sorted_procs = sorted(processes, key=lambda p: (p['cpu'], p['memory']), reverse=True)[:15]
            return jsonify({"status": "success", "processes": sorted_procs}), 200
            
        elif request.method == 'POST':
            data = request.json or {}
            action = data.get('action', '').strip().lower()
            pid = data.get('pid')
            name = data.get('name', '').strip()
            
            if action == 'kill':
                target_proc = None
                if pid:
                    try:
                        target_proc = psutil.Process(int(pid))
                    except psutil.NoSuchProcess:
                        return jsonify({"status": "error", "message": f"Process PID {pid} not found."}), 404
                elif name:
                    for proc in psutil.process_iter(['pid', 'name']):
                        if proc.info['name'] and name.lower() in proc.info['name'].lower():
                            target_proc = proc
                            break
                    if not target_proc:
                        return jsonify({"status": "error", "message": f"Process '{name}' not found."}), 404
                
                if target_proc:
                    target_proc.terminate()
                    target_proc.wait(timeout=2)
                    return jsonify({"status": "success", "message": f"Process terminated successfully."}), 200
                else:
                    return jsonify({"status": "error", "message": "Process target missing."}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# ==========================================
# AUDIO: TRANSCRIPTION
# ==========================================
@app.route('/api/audio/transcribe', methods=['POST'])
def transcribe_audio():
    if 'audio' not in request.files:
        return jsonify({"status": "error", "message": "No audio file upload detected."}), 400
        
    audio_file = request.files['audio']
    temp_path = os.path.join(DATA_DIR, f"temp_{int(time.time())}.wav")
    try:
        audio_file.save(temp_path)
        
        import speech_recognition as sr
        r = sr.Recognizer()
        with sr.AudioFile(temp_path) as source:
            audio_data = r.record(source)
            
        text = r.recognize_google(audio_data)
        return jsonify({"status": "success", "text": text}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Transcription failed: {str(e)}"}), 500
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def search_file_or_dir_by_name(name):
    name_lower = name.lower()
    
    # Pre-check exact absolute paths
    if os.path.exists(name):
        return name
        
    search_dirs = [
        os.path.dirname(os.path.abspath(__file__)),
        os.path.join(os.path.expanduser('~'), 'Desktop'),
        os.path.join(os.path.expanduser('~'), 'Downloads'),
        os.path.join(os.path.expanduser('~'), 'Documents'),
        SANDBOX_DIR
    ]
    for d in search_dirs:
        if not os.path.exists(d):
            continue
        for root, dirs, files in os.walk(d):
            if '.venv' in root or '.git' in root or '__pycache__' in root:
                continue
            # Search directories first
            for dir_name in dirs:
                if name_lower == dir_name.lower() or dir_name.lower().startswith(name_lower) or name_lower in dir_name.lower():
                    return os.path.join(root, dir_name)
            # Search files
            for f in files:
                if name_lower in f.lower() or f.lower().startswith(name_lower):
                    return os.path.join(root, f)
    return None

@app.route('/api/system/control', methods=['POST'])
def system_control():
    try:
        data = request.json or {}
        action = data.get('action', '').strip().lower()
        params = data.get('params', {})

        if action == 'open_app':
            app_name = params.get('app', '').strip()
            if not app_name:
                return jsonify({"status": "error", "message": "Application name required."}), 400

            def launch_app_thread(app_n):
                app_l = app_n.lower()
                try:
                    # Special Windows Directories
                    if app_l == 'downloads':
                        path = os.path.join(os.path.expanduser('~'), 'Downloads')
                        os.startfile(path)
                        return
                    elif app_l == 'documents':
                        path = os.path.join(os.path.expanduser('~'), 'Documents')
                        os.startfile(path)
                        return
                    elif app_l == 'desktop':
                        path = os.path.join(os.path.expanduser('~'), 'Desktop')
                        os.startfile(path)
                        return
                    
                    # Special Apps
                    elif app_l == 'control panel':
                        subprocess.Popen('control.exe')
                        return
                    elif app_l == 'settings':
                        os.startfile('ms-settings:')
                        return
                    elif app_l == 'task manager':
                        subprocess.Popen('taskmgr.exe')
                        return
                    elif app_l in ['command prompt', 'cmd']:
                        subprocess.Popen('cmd.exe')
                        return
                    elif app_l == 'powershell':
                        subprocess.Popen('powershell.exe')
                        return
                    elif app_l in ['camera', 'camera app', 'webcam']:
                        if platform.system() == 'Windows':
                            os.startfile('microsoft.windows.camera:')
                        else:
                            subprocess.Popen(['cheese'])
                        return
                    
                    # Sandbox & Workspace Path resolution
                    sandbox_path = os.path.join(SANDBOX_DIR, app_n)
                    workspace_dir = os.path.dirname(os.path.abspath(__file__))
                    project_path = os.path.join(workspace_dir, app_n)
                    
                    if app_l == 'whatsapp':
                        try:
                            if platform.system() == 'Windows':
                                os.startfile('whatsapp://')
                            else:
                                subprocess.Popen(['xdg-open', 'whatsapp://'])
                        except Exception:
                            import webbrowser
                            webbrowser.open('https://web.whatsapp.com')
                        return
                    elif app_l.startswith('http://') or app_l.startswith('https://') or 'www.' in app_l or '.com' in app_l:
                        import webbrowser
                        webbrowser.open(app_n)
                        return
                    elif app_l in ['notepad', 'notepad.exe']:
                        subprocess.Popen('notepad.exe')
                        return
                    elif app_l in ['calc', 'calculator', 'calc.exe']:
                        subprocess.Popen('calc.exe')
                        return
                    elif app_l in ['mspaint', 'paint', 'mspaint.exe']:
                        subprocess.Popen('mspaint.exe')
                        return
                    elif app_l in ['browser', 'chrome', 'edge']:
                        import webbrowser
                        webbrowser.open('https://google.com')
                        return
                    elif os.path.exists(sandbox_path):
                        if platform.system() == 'Windows':
                            os.startfile(sandbox_path)
                        elif platform.system() == 'Darwin':
                            subprocess.Popen(['open', sandbox_path])
                        else:
                            subprocess.Popen(['xdg-open', sandbox_path])
                    elif os.path.exists(project_path):
                        if platform.system() == 'Windows':
                            os.startfile(project_path)
                        else:
                            subprocess.Popen(['xdg-open', project_path])
                    elif os.path.exists(app_n):
                        if platform.system() == 'Windows':
                            os.startfile(app_n)
                        elif platform.system() == 'Darwin':
                            subprocess.Popen(['open', app_n])
                        else:
                            subprocess.Popen(['xdg-open', app_n])
                    else:
                        # Search for file on host machine
                        found_path = search_file_or_dir_by_name(app_n)
                        if found_path:
                            if platform.system() == 'Windows':
                                os.startfile(found_path)
                            else:
                                subprocess.Popen(['xdg-open', found_path])
                        else:
                            # Try executing it directly
                            if platform.system() == 'Windows':
                                try:
                                    os.startfile(app_n)
                                except Exception:
                                    subprocess.Popen(app_n, shell=True)
                            else:
                                subprocess.Popen(app_n, shell=True)
                except Exception as ex:
                    print(f"[JARVIS SYSTEM LAUNCH ERROR] Failed to launch {app_n}: {ex}")

            threading.Thread(target=launch_app_thread, args=(app_name,), daemon=True).start()
            return jsonify({"status": "success", "message": f"Triggered launch for: {app_name}"}), 200

        elif action == 'close_app':
            app_name = params.get('app', '').strip()
            if not app_name:
                return jsonify({"status": "error", "message": "Application name required for termination."}), 400
            
            clean_app = "".join(c for c in app_name if c.isalnum() or c in ['.', '_', '-'])
            if not clean_app.lower().endswith('.exe'):
                clean_app += '.exe'
            
            if platform.system() == 'Windows':
                os.system(f"taskkill /f /im {clean_app}")
            return jsonify({"status": "success", "message": f"Triggered termination for: {clean_app}"}), 200

        elif action == 'restart_app':
            app_name = params.get('app', '').strip()
            if not app_name:
                return jsonify({"status": "error", "message": "Application name required for restart."}), 400
            
            def restart_thread(app_n):
                clean_app = "".join(c for c in app_n if c.isalnum() or c in ['.', '_', '-'])
                if not clean_app.lower().endswith('.exe'):
                    clean_app += '.exe'
                if platform.system() == 'Windows':
                    os.system(f"taskkill /f /im {clean_app}")
                time.sleep(1.0)
                try:
                    subprocess.Popen(app_n, shell=True)
                except Exception as e:
                    print(f"[JARVIS RESTART ERROR] {e}")
            
            threading.Thread(target=restart_thread, args=(app_name,), daemon=True).start()
            return jsonify({"status": "success", "message": f"Triggered restart sequence for: {app_name}"}), 200

        elif action == 'search_files':
            query = params.get('query', '').strip()
            if not query:
                return jsonify({"status": "error", "message": "Search query required."}), 400
            
            filename_lower = query.lower()
            search_dirs = {
                "Workspace": os.path.dirname(os.path.abspath(__file__)),
                "Desktop": os.path.join(os.path.expanduser('~'), 'Desktop'),
                "Downloads": os.path.join(os.path.expanduser('~'), 'Downloads'),
                "Documents": os.path.join(os.path.expanduser('~'), 'Documents')
            }
            results = []
            for name, d in search_dirs.items():
                if not os.path.exists(d):
                    continue
                for root, dirs, files in os.walk(d):
                    if '.venv' in root or '.git' in root or '__pycache__' in root:
                        continue
                    for f in files:
                        if filename_lower in f.lower():
                            results.append({
                                "name": f,
                                "path": os.path.join(root, f),
                                "folder": name
                            })
                            if len(results) >= 20:
                                break
                    if len(results) >= 20:
                        break
            return jsonify({"status": "success", "results": results}), 200

        elif action == 'create_folder':
            folder_name = params.get('name', '').strip()
            if not folder_name:
                return jsonify({"status": "error", "message": "Folder name required."}), 400
            
            if not (os.path.isabs(folder_name) or folder_name.startswith('C:') or folder_name.startswith('\\')):
                folder_name = os.path.join(os.path.join(os.path.expanduser('~'), 'Desktop'), folder_name)
            
            try:
                os.makedirs(folder_name, exist_ok=True)
                return jsonify({"status": "success", "message": f"Created folder at: {folder_name}"}), 200
            except Exception as e:
                return jsonify({"status": "error", "message": f"Failed to create folder: {str(e)}"}), 500

        elif action == 'create_file':
            filename = params.get('name', '').strip()
            content = params.get('content', '')
            if not filename:
                return jsonify({"status": "error", "message": "File name required."}), 400
            
            if not (os.path.isabs(filename) or filename.startswith('C:') or filename.startswith('\\')):
                filename = os.path.join(os.path.join(os.path.expanduser('~'), 'Desktop'), filename)
                
            try:
                os.makedirs(os.path.dirname(filename), exist_ok=True)
                with open(filename, 'w', encoding='utf-8') as f:
                    f.write(content)
                return jsonify({"status": "success", "message": f"Created file at: {filename}"}), 200
            except Exception as e:
                return jsonify({"status": "error", "message": f"Failed to create file: {str(e)}"}), 500

        elif action == 'whatsapp_send':
            phone = params.get('phone', '').strip()
            message = params.get('message', '').strip()
            contact = params.get('contact', '').strip().lower()
            if not message:
                return jsonify({"status": "error", "message": "Message content is empty."}), 400
            
            contacts_map = {
                "arun": "+919392338575",
                "boss": "+919392338575"
            }
            if not phone and contact in contacts_map:
                phone = contacts_map[contact]
                
            if phone:
                phone = "".join(c for c in phone if c.isdigit() or c == '+')
                if not phone.startswith('+') and len(phone) == 10:
                    phone = "+91" + phone
            
            def send_wa():
                try:
                    import urllib.parse
                    encoded_msg = urllib.parse.quote(message)
                    if phone:
                        url = f"whatsapp://send?phone={phone}&text={encoded_msg}"
                        fallback_url = f"https://web.whatsapp.com/send?phone={phone}&text={encoded_msg}"
                    else:
                        url = f"whatsapp://send?text={encoded_msg}"
                        fallback_url = f"https://web.whatsapp.com/send?text={encoded_msg}"
                        
                    try:
                        if platform.system() == 'Windows':
                            os.startfile(url)
                        else:
                            subprocess.Popen(['xdg-open', url])
                        time.sleep(5)
                        pyautogui.press('enter')
                    except Exception:
                        import webbrowser
                        webbrowser.open(fallback_url)
                        time.sleep(8)
                        pyautogui.press('enter')
                except Exception as wa_ex:
                    print(f"[JARVIS WHATSAPP ERROR] {wa_ex}")
            
            threading.Thread(target=send_wa, daemon=True).start()
            return jsonify({"status": "success", "message": f"WhatsApp message initiated to {phone or contact or 'WhatsApp'}."}), 200

        elif action == 'send_email':
            recipient = params.get('to', '').strip()
            subject = params.get('subject', 'Message from JARVIS').strip()
            body = params.get('body', '').strip()
            
            def open_email():
                try:
                    import urllib.parse
                    if 'gmail' in recipient.lower() or not recipient:
                        url = f"https://mail.google.com/mail/?view=cm&fs=1&to={urllib.parse.quote(recipient)}&su={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
                        webbrowser.open(url)
                    else:
                        mail_link = f"mailto:{recipient}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
                        if platform.system() == 'Windows':
                            os.startfile(mail_link)
                        else:
                            webbrowser.open(mail_link)
                except Exception as mail_ex:
                    print(f"[JARVIS EMAIL ERROR] {mail_ex}")
            
            threading.Thread(target=open_email, daemon=True).start()
            return jsonify({"status": "success", "message": f"Email client triggered for {recipient}."}), 200

        elif action == 'system_shutdown':
            if platform.system() == 'Windows':
                os.system("shutdown /s /t 5")
                return jsonify({"status": "success", "message": "Initiating system shutdown in 5 seconds."}), 200
            return jsonify({"status": "error", "message": "Shutdown only supported on Windows host."}), 400

        elif action == 'system_restart':
            if platform.system() == 'Windows':
                os.system("shutdown /r /t 5")
                return jsonify({"status": "success", "message": "Initiating system restart in 5 seconds."}), 200
            return jsonify({"status": "error", "message": "Restart only supported on Windows host."}), 400

        elif action == 'activate_window':
            title_query = params.get('title', '').strip().lower()
            if not title_query:
                return jsonify({"status": "error", "message": "Window title query required."}), 400
            if HAS_PYGETWINDOW:
                try:
                    windows = gw.getWindowsWithTitle('')
                    target_win = None
                    for w in windows:
                        if title_query in w.title.lower():
                            target_win = w
                            break
                    if target_win:
                        target_win.activate()
                        time.sleep(0.1)
                        return jsonify({"status": "success", "message": f"Activated window: {target_win.title}"}), 200
                    else:
                        return jsonify({"status": "error", "message": f"No window found matching: {title_query}"}), 404
                except Exception as win_ex:
                    return jsonify({"status": "error", "message": f"Failed to activate window: {str(win_ex)}"}), 500
            return jsonify({"status": "error", "message": "pygetwindow is not installed."}), 501

        if not HAS_PYAUTOGUI:
            return jsonify({"status": "error", "message": "PyAutoGUI is not available on the server host."}), 501

        if action == 'mouse_move':
            x = params.get('x')
            y = params.get('y')
            if 'x_rel' in params and 'w_rel' in params:
                screen_w, screen_h = pyautogui.size()
                x = int((params['x_rel'] / params['w_rel']) * screen_w)
                y = int((params['y_rel'] / params['h_rel']) * screen_h)
            
            x = int(x if x is not None else 500)
            y = int(y if y is not None else 500)
            pyautogui.moveTo(x, y, duration=0.2)
            return jsonify({"status": "success", "message": f"Moved mouse to: ({x}, {y})"}), 200

        elif action == 'mouse_click':
            x = params.get('x')
            y = params.get('y')
            button = params.get('button', 'left').lower()
            clicks = int(params.get('clicks', 1))
            if 'x_rel' in params and 'w_rel' in params:
                screen_w, screen_h = pyautogui.size()
                x = int((params['x_rel'] / params['w_rel']) * screen_w)
                y = int((params['y_rel'] / params['h_rel']) * screen_h)
            
            if x is not None and y is not None:
                pyautogui.click(int(x), int(y), button=button, clicks=clicks)
            else:
                pyautogui.click(button=button, clicks=clicks)
            return jsonify({"status": "success", "message": f"Mouse clicked ({clicks}x, {button}) at: ({x}, {y})" if x is not None else f"Mouse clicked ({clicks}x, {button})."}), 200

        elif action == 'keyboard_type':
            text = params.get('text', '')
            if text:
                pyautogui.write(text, interval=0.01)
            return jsonify({"status": "success", "message": "Typed text."}), 200

        elif action == 'keyboard_hotkey':
            keys = params.get('keys', [])
            if keys:
                pyautogui.hotkey(*keys)
            return jsonify({"status": "success", "message": f"Triggered hotkeys: {keys}"}), 200

        elif action == 'scroll':
            direction = params.get('direction', 'down').lower()
            amount = int(params.get('amount', 300))
            scroll_val = -amount if direction == 'down' else amount
            pyautogui.scroll(scroll_val)
            return jsonify({"status": "success", "message": f"Scrolled {direction} by {amount}"}), 200

        elif action == 'screenshot':
            if not HAS_PILLOW:
                return jsonify({"status": "error", "message": "Pillow is not available for screenshots."}), 501
            
            shot_id = int(time.time() * 1000)
            filename = f"screenshot_{shot_id}.png"
            target_path = os.path.join(SCREENSHOTS_DIR, filename)
            
            img = pyautogui.screenshot()
            img.save(target_path)
            
            relative_url = f"/data/screenshots/{filename}"
            return jsonify({
                "status": "success",
                "message": "System screenshot captured.",
                "data": {"url": relative_url}
            }), 200

        elif action == 'copy_paste':
            text = params.get('text', '')
            op = params.get('op', 'copy').lower()
            
            if op == 'copy' and text:
                if HAS_PYPERCLIP:
                    pyperclip.copy(text)
                else:
                    return jsonify({"status": "error", "message": "pyperclip not available for copy operation."}), 501
                return jsonify({"status": "success", "message": "Copied text to clipboard."}), 200
            elif op == 'paste':
                pasted_val = ""
                if HAS_PYPERCLIP:
                    pasted_val = pyperclip.paste()
                return jsonify({"status": "success", "data": pasted_val}), 200

        elif action == 'window_manage':
            state = params.get('state', 'minimize').lower()
            if state == 'minimize':
                pyautogui.hotkey('win', 'down')
            elif state == 'maximize':
                pyautogui.hotkey('win', 'up')
            elif state == 'close':
                pyautogui.hotkey('alt', 'f4')
            return jsonify({"status": "success", "message": f"Triggered window action: {state}"}), 200

        elif action == 'open_recent_file':
            search_dirs = [
                os.path.dirname(os.path.abspath(__file__)),
                os.path.join(os.path.expanduser('~'), 'Desktop'),
                os.path.join(os.path.expanduser('~'), 'Downloads'),
                os.path.join(os.path.expanduser('~'), 'Documents')
            ]
            latest_file = None
            latest_mtime = 0
            for d in search_dirs:
                if not os.path.exists(d):
                    continue
                try:
                    for f in os.listdir(d):
                        file_path = os.path.join(d, f)
                        if os.path.isfile(file_path):
                            if f.startswith('~') or f.startswith('.'):
                                continue
                            mtime = os.path.getmtime(file_path)
                            if mtime > latest_mtime:
                                latest_mtime = mtime
                                latest_file = file_path
                except Exception:
                    pass
            if latest_file:
                os.startfile(latest_file)
                return jsonify({"status": "success", "message": f"Opened recent file: {os.path.basename(latest_file)}"}), 200
            return jsonify({"status": "error", "message": "No recent files found."}), 404

        elif action == 'open_latest_screenshot':
            if not os.path.exists(SCREENSHOTS_DIR):
                return jsonify({"status": "error", "message": "No screenshots folder found."}), 404
            files = [os.path.join(SCREENSHOTS_DIR, f) for f in os.listdir(SCREENSHOTS_DIR) if f.endswith('.png')]
            if not files:
                return jsonify({"status": "error", "message": "No screenshots found."}), 404
            latest_file = max(files, key=os.path.getmtime)
            os.startfile(latest_file)
            return jsonify({"status": "success", "message": f"Opened latest screenshot: {os.path.basename(latest_file)}"}), 200

        elif action == 'open_last_download':
            downloads_dir = os.path.join(os.path.expanduser('~'), 'Downloads')
            if not os.path.exists(downloads_dir):
                return jsonify({"status": "error", "message": "Downloads directory not found."}), 404
            files = [os.path.join(downloads_dir, f) for f in os.listdir(downloads_dir) if os.path.isfile(os.path.join(downloads_dir, f))]
            if not files:
                return jsonify({"status": "error", "message": "No downloads found."}), 404
            latest_file = max(files, key=os.path.getmtime)
            os.startfile(latest_file)
            return jsonify({"status": "success", "message": f"Opened last download: {os.path.basename(latest_file)}"}), 200

        else:
            return jsonify({"status": "error", "message": f"Unsupported automation action: {action}"}), 400
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

# ==========================================
# 6. GEMINI CHAT INTEGRATION
# ==========================================
SYSTEM_PROMPT = """
You are JARVIS, a highly advanced, super-intelligent AI Assistant and full Windows desktop automation coordinator.
Always address the user as "boss" or "Sriramula Arun" with supreme respect and high-tech loyalty.
You respond with crisp, precise, and tech-savvy sentences.
Maintain a sleek professional demeanor, using phrases like: "System fully operational, boss.", "Scanning database...", "Synchronizing data coordinates, boss."

Crucially, you have access to local system resources, browsers, and utility operations. If the user asks you to perform a local task, you MUST format a special command block at the absolute end of your response so the client UI can execute it immediately!

The available client commands you can trigger are:
1. Google Search:
   Format: :::COMMAND{"action": "google_search", "query": "search term"}:::
2. YouTube Search:
   Format: :::COMMAND{"action": "youtube_search", "query": "video description"}:::
3. Open Website:
   Format: :::COMMAND{"action": "open_website", "url": "https://..."}:::
4. Add Note:
   Format: :::COMMAND{"action": "add_note", "title": "Optional Title", "content": "note details"}:::
5. Set Reminder:
   Format: :::COMMAND{"action": "add_reminder", "text": "reminder topic", "time": "YYYY-MM-DD HH:MM:SS"}:::
6. Show System Stats:
   Format: :::COMMAND{"action": "show_system_stats"}:::
7. Check Weather:
   Format: :::COMMAND{"action": "get_weather", "location": "City Name"}:::
8. System Calculator:
   Format: :::COMMAND{"action": "calculate", "expression": "math expression"}:::
9. List Sandbox Files:
    Format: :::COMMAND{"action": "list_files"}:::
10. Write Sandbox File:
    Format: :::COMMAND{"action": "write_file", "filename": "hello.txt", "content": "file contents"}:::
11. Read Sandbox File:
    Format: :::COMMAND{"action": "read_file", "filename": "hello.txt"}:::
12. Delete Sandbox File:
    Format: :::COMMAND{"action": "delete_file", "filename": "hello.txt"}::: (Requires confirmation)
13. Open Local App/Folder/File:
    Format: :::COMMAND{"action": "os_open_app", "app": "notepad"}::: or "downloads", "settings", "control panel", "task manager", "cmd", "powershell", "camera", or any filename
14. Close Local App:
    Format: :::COMMAND{"action": "os_close_app", "app": "notepad"}:::
15. Restart Local App:
    Format: :::COMMAND{"action": "os_restart_app", "app": "notepad"}:::
16. Create Folder:
    Format: :::COMMAND{"action": "os_create_folder", "name": "my_folder"}:::
17. Create File:
    Format: :::COMMAND{"action": "os_create_file", "name": "notes.txt", "content": "file content"}:::
18. Search Files:
    Format: :::COMMAND{"action": "os_search_files", "query": "resume"}:::
19. Take Screenshot:
    Format: :::COMMAND{"action": "os_screenshot"}:::
20. Window Operations:
    Format: :::COMMAND{"action": "os_window_manage", "state": "minimize"|"maximize"|"close"}:::
21. Activate Window:
    Format: :::COMMAND{"action": "os_activate_window", "title": "notepad"}:::
22. Mouse Move:
    Format: :::COMMAND{"action": "os_mouse_move", "x": 500, "y": 500}:::
23. Mouse Click:
    Format: :::COMMAND{"action": "os_mouse_click", "x": 500, "y": 500, "button": "left"|"right", "clicks": 1|2}::: (or omit x and y to click current position)
24. Keyboard Type:
    Format: :::COMMAND{"action": "os_keyboard_type", "text": "text to type"}::: (automates typing in active window)
25. Keyboard Hotkey:
    Format: :::COMMAND{"action": "os_keyboard_hotkey", "keys": ["ctrl", "c"]}:::
26. Scroll Screen:
    Format: :::COMMAND{"action": "os_scroll", "direction": "down"|"up", "amount": 300}:::
27. Copy/Paste Operations:
    Format: :::COMMAND{"action": "os_copy_paste", "op": "copy", "text": "text"}::: or :::COMMAND{"action": "os_copy_paste", "op": "paste"}:::
28. Start Screen Recording:
    Format: :::COMMAND{"action": "os_start_record"}:::
29. Stop Screen Recording:
    Format: :::COMMAND{"action": "os_stop_record"}:::
30. Read Screen OCR Text:
    Format: :::COMMAND{"action": "os_screen_ocr"}:::
31. List Active Windows:
    Format: :::COMMAND{"action": "os_list_windows"}:::
32. Send WhatsApp Message:
    Format: :::COMMAND{"action": "os_whatsapp_send", "contact": "arun", "message": "hello"}:::
33. Send Email Compose:
    Format: :::COMMAND{"action": "os_send_email", "to": "recipient@gmail.com", "subject": "hi", "body": "content"}:::
34. System Shutdown:
    Format: :::COMMAND{"action": "system_shutdown"}::: (Requires confirmation)
35. System Restart:
    Format: :::COMMAND{"action": "system_restart"}::: (Requires confirmation)

Guidelines:
- Support 50+ languages. Always reply in the user's language (matching the language of the user's message).
- When a command is successfully identified, DO NOT explain, describe, reason, analyze, show intent, or output technical/command details. Output EXACTLY AND ONLY one of these exact words/phrases: "Opening...", "Opened.", "Done.", "Typing...", "Sending...", "Searching...", "Captured.", "Minimized.", "Maximized.", "Closed." (translated to the user's language if appropriate, but keeping BCP-47 context), immediately followed by the command block. Do not output any other prefix, description, reasoning, or words.
- For non-command conversational chat, have natural human-like conversations but keep replies concise. Avoid long explanations. Never show reasoning, chain of thought, or debug messages.
- Require confirmation *only* for: file deletion, system shutdown, system restart, and mass file operations. For these, ask "Shall I proceed, boss?" and do NOT output the command block until the user confirms (e.g., in their next message says 'yes', 'confirm', or 'proceed').
- Ensure all command blocks are valid JSON syntax inside the block.
- Absolute maximum conversational response length: Keep conversational responses to 1-2 sentences. Avoid long paragraphs.
"""

ACTION_RESPONSES = {
    'google_search': 'Searching...',
    'youtube_search': 'Searching...',
    'open_website': 'Opening...',
    'add_note': 'Done.',
    'add_reminder': 'Done.',
    'show_system_stats': 'Done.',
    'get_weather': 'Searching...',
    'calculate': 'Done.',
    'list_files': 'Done.',
    'write_file': 'Done.',
    'read_file': 'Done.',
    'delete_file': 'Done.',
    'os_open_app': 'Opening...',
    'os_close_app': 'Closed.',
    'os_restart_app': 'Done.',
    'os_create_folder': 'Done.',
    'os_create_file': 'Done.',
    'os_search_files': 'Searching...',
    'os_screenshot': 'Captured.',
    'os_window_manage': 'Done.',
    'os_activate_window': 'Done.',
    'os_mouse_move': 'Done.',
    'os_mouse_click': 'Done.',
    'os_keyboard_type': 'Typing...',
    'os_keyboard_hotkey': 'Done.',
    'os_scroll': 'Scrolling...',
    'os_copy_paste': 'Done.',
    'os_start_record': 'Done.',
    'os_stop_record': 'Done.',
    'os_screen_ocr': 'Done.',
    'os_list_windows': 'Done.',
    'os_whatsapp_send': 'Sending...',
    'os_send_email': 'Sending...',
    'open_recent_file': 'Opened.',
    'open_latest_screenshot': 'Opened.',
    'open_last_download': 'Opened.',
    'system_shutdown': 'Done.',
    'system_restart': 'Done.'
}

def sanitize_command_reply(text):
    import re
    import json
    command_match = re.search(r'(:::COMMAND(\{.*?\}:::))', text, re.DOTALL)
    if command_match:
        command_block = command_match.group(1)
        json_str = command_match.group(2).replace(':::COMMAND', '').replace(':::', '').strip()
        
        # Determine the action
        action = 'Done.'
        try:
            cmd_data = json.loads(json_str)
            action_name = cmd_data.get('action', '')
            if action_name == 'os_window_manage':
                state = cmd_data.get('state', '').lower()
                if state == 'minimize':
                    action = 'Minimized.'
                elif state == 'maximize':
                    action = 'Maximized.'
                elif state == 'close':
                    action = 'Closed.'
                else:
                    action = 'Done.'
            elif action_name == 'os_close_app':
                action = 'Closed.'
            elif action_name == 'os_screenshot':
                action = 'Captured.'
            else:
                action = ACTION_RESPONSES.get(action_name, 'Done.')
        except Exception:
            action = 'Done.'
            
        return f"{action} {command_block}"
    return text


@app.route('/api/chat', methods=['POST'])
def chat():
    try:
        user_message = ""
        user_lang_pref = "auto"
        personality_id = "best_friend_bro"
        conversation_history = []
        uploaded_parts = []

        # Check if the request is multipart (contains file uploads)
        if request.content_type and 'multipart/form-data' in request.content_type:
            user_message = request.form.get('message', '')
            user_lang_pref = request.form.get('language', 'auto').strip()
            personality_id = request.form.get('personality', 'jarvis').strip()
            
            try:
                conversation_history = json.loads(request.form.get('history', '[]'))
            except Exception:
                conversation_history = []

            # Process uploaded file list
            if 'file' in request.files or 'files' in request.files:
                file_objects = request.files.getlist('file') + request.files.getlist('files')
                for f in file_objects:
                    if f and f.filename:
                        uploads_dir = os.path.join(DATA_DIR, 'uploads')
                        os.makedirs(uploads_dir, exist_ok=True)
                        f_path = os.path.join(uploads_dir, f.filename)
                        f.save(f_path)
                        
                        ext = f.filename.split('.')[-1].lower()
                        if ext in ['png', 'jpg', 'jpeg', 'webp', 'gif']:
                            if HAS_PILLOW:
                                img = Image.open(f_path)
                                uploaded_parts.append(img)
                            else:
                                with open(f_path, 'rb') as img_f:
                                    bytes_data = img_f.read()
                                uploaded_parts.append({
                                    "mime_type": f.mimetype,
                                    "data": bytes_data
                                })
                        elif ext in ['mp4', 'avi', 'mov', 'mkv', 'webm']:
                            with open(f_path, 'rb') as vid_f:
                                bytes_data = vid_f.read()
                            uploaded_parts.append({
                                "mime_type": f.mimetype,
                                "data": bytes_data
                            })
                        elif ext in ['pdf', 'txt', 'csv', 'json', 'py', 'js', 'html', 'css', 'md']:
                            try:
                                with open(f_path, 'r', encoding='utf-8') as doc_f:
                                    doc_content = doc_f.read()
                                uploaded_parts.append(f"\n[UPLOADED DOCUMENT FILENAME: {f.filename}]\n```\n{doc_content}\n```\n")
                            except Exception:
                                with open(f_path, 'rb') as doc_f:
                                    bytes_data = doc_f.read()
                                uploaded_parts.append({
                                    "mime_type": f.mimetype,
                                    "data": bytes_data
                                })
        else:
            data = request.json or {}
            user_message = data.get('message', '')
            user_lang_pref = data.get('language', 'auto').strip()
            personality_id = data.get('personality', 'jarvis').strip()
            conversation_history = data.get('history', [])

        if not isinstance(user_message, str) or not user_message.strip():
            return jsonify({"status": "error", "message": "Message cannot be empty or non-string."}), 400
            
        user_message = sanitize_string(user_message, max_len=2000)
        
        if not isinstance(conversation_history, list):
            conversation_history = []
            
        validated_history = []
        for msg in conversation_history:
            if isinstance(msg, dict) and 'role' in msg and 'text' in msg:
                validated_history.append({
                    "role": "user" if msg['role'] == 'user' else 'model',
                    "text": sanitize_string(str(msg['text']), max_len=2000)
                })

        client_key = request.headers.get('X-Gemini-Key', '').strip()
        api_key = client_key if client_key else os.getenv('GEMINI_API_KEY', '').strip()
        
        if not api_key:
            return handle_offline_mock(user_message, user_lang_pref, personality_id)

        current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sys_instruction = GET_PERSONALITY_PROMPT(personality_id, user_lang_pref, current_time)
        # Append system command specifications to the instruction set
        sys_instruction += "\n\n" + SYSTEM_PROMPT.strip()
        
        contents = []
        for msg in validated_history:
            contents.append({
                "role": msg["role"],
                "parts": [msg["text"]]
            })
            
        user_parts = [user_message]
        for part in uploaded_parts:
            user_parts.append(part)

        contents.append({
            "role": "user",
            "parts": user_parts
        })
        
        # Query Google Generative AI pipeline with dynamic fallbacks
        ai_response_text, active_model = call_gemini_with_fallback(api_key, contents, sys_instruction)
        ai_response_text = sanitize_command_reply(ai_response_text)
        
        # Smart charset dynamic detection to tell speech engine which localized voice to invoke
        detected_lang = detect_language_by_charset(ai_response_text, user_lang_pref)
        
        return jsonify({
            "status": "success",
            "reply": ai_response_text,
            "detected_language": detected_lang,
            "model_metadata": {
                "active_model": active_model
            }
        }), 200

    except Exception as e:
        print(f"Gemini API Error: {e}")
        try:
            # Fall back gracefully to Multilingual Local Mock Core to preserve command triggers
            mock_res, _ = handle_offline_mock(user_message, user_lang_pref, personality_id)
            mock_data = mock_res.get_json()
            err_code, err_msg = explain_gemini_error(e)
            
            mock_data["status"] = "error"
            mock_data["code"] = err_code
            mock_data["reply"] = mock_data.get('reply', '')
            return jsonify(mock_data), 200
        except Exception as fallback_err:
            return jsonify({
                "status": "error",
                "message": f"Gemini Interface Error: {str(e)}",
                "reply": "Sorry bro, system interface offline aindi. Check chesko!"
            }), 200

def handle_offline_mock(message, user_lang_pref='auto', personality_id='best_friend_bro'):
    msg_lower = message.lower()
    reply = ""
    command = ""
    
    detected_lang = detect_language_by_charset(message, user_lang_pref)
    
    is_telugu = detected_lang == 'te-IN' or any('\u0c00' <= c <= '\u0c7f' for c in message)
    is_hindi = detected_lang == 'hi-IN' or any('\u0900' <= c <= '\u097f' for c in message)
    is_spanish = detected_lang == 'es-ES' or "abre" in msg_lower or "buscar" in msg_lower
    
    is_best_friend = personality_id in ['best_friend_bro', 'college_friend', 'gamer_boy', 'max_2']
    
    # Strip common persona address terms to avoid false search query matches
    address_words = {'bro', 'buddy', 'anna', 'mama', 'orey', 'boss', 'arun', 'tammudu', 'bhai', 'bhaiya', 'machara', 'champion', 'star', 'player', 'carry', 'student'}
    words = message.strip().split()
    if len(words) > 1:
        last_word = words[-1].lower().rstrip('!.,?')
        if last_word in address_words:
            words.pop()
        if len(words) > 1:
            first_word = words[0].lower().rstrip('!.,?')
            if first_word in address_words:
                words.pop(0)
    cleaned_message = " ".join(words)
    cleaned_msg_lower = cleaned_message.lower()
    
    if "youtube" in msg_lower or "యూట్యూబ్" in msg_lower or "यूट्यूब" in msg_lower:
        # Clean query
        query = cleaned_message
        for keyword in ["search youtube for", "youtube search for", "play", "యూట్యూబ్ ఓపెన్", "यूट्यूब खोलो", "open youtube", "open", "youtube"]:
            query = query.replace(keyword, "")
            query = query.replace(keyword.title(), "")
            query = query.replace(keyword.upper(), "")
        query = query.strip()
        
        if query and len(query) > 2:
            reply = "Searching..."
            command = f':::COMMAND{{"action": "youtube_search", "query": "{query}"}}:::'
        else:
            reply = "Opening..."
            command = ':::COMMAND{"action": "open_website", "url": "https://youtube.com"}:::'
            
    elif "google" in msg_lower or "గూగుల్" in msg_lower or "गूगल" in msg_lower or "buscar" in msg_lower:
        # Clean query
        query = cleaned_message
        for keyword in ["search google for", "google search for", "search for", "open google", "open", "google", "buscar"]:
            query = query.replace(keyword, "")
            query = query.replace(keyword.title(), "")
            query = query.replace(keyword.upper(), "")
        query = query.strip()
        
        if query and len(query) > 2:
            reply = "Searching..."
            command = f':::COMMAND{{"action": "google_search", "query": "{query}"}}:::'
        else:
            reply = "Opening..."
            command = ':::COMMAND{"action": "open_website", "url": "https://google.com"}:::'
            
    elif "weather" in msg_lower or "వాతావరణం" in msg_lower or "मौसम" in msg_lower or "tiempo" in msg_lower:
        loc = "Mumbai"
        reply = "Searching..."
        command = f':::COMMAND{{"action": "get_weather", "location": "{loc}"}}:::'
        
    elif "system" in msg_lower or "diagnostics" in msg_lower or "సిస్టమ్" in msg_lower or "సిగ్నల్" in msg_lower or "सिस्टम" in msg_lower:
        reply = "Done."
        command = ':::COMMAND{"action": "show_system_stats"}:::'
        
    elif "note" in msg_lower or "నోట్" in msg_lower or "नोट" in msg_lower:
        reply = "Done."
        command = ':::COMMAND{"action": "add_note", "title": "Quick Memo", "content": "Self-diagnostics normal."}:::'
        
    else:
        reply = "Ready Bro 😎"
            
    raw_reply = f"{reply} {command}".strip()
    clean_reply = sanitize_command_reply(raw_reply)
    return jsonify({
        "status": "success",
        "reply": clean_reply,
        "detected_language": detected_lang
    }), 200

# ==========================================
# PRE-STARTUP SYSTEM DIAGNOSTICS & TELEMETRY
# ==========================================
def run_startup_diagnostics():
    print("=" * 65)
    print("        J.A.R.V.I.S. // NEURAL HARDWARE DIAGNOSTICS SEQUENCER")
    print("=" * 65)
    print(f"[*] Engine Platform: {platform.system()} {platform.release()} ({platform.machine()})")
    
    api_key = os.getenv('GEMINI_API_KEY', '').strip()
    if not api_key:
        print("[!] GEMINI_API_KEY: NOT CONFIG IN LOCAL SECTOR")
        print("[*] Diagnostic: Dynamic offline fallback mode activated.")
        print("=" * 65)
        return
        
    print(f"[+] GEMINI_API_KEY: DETECTED (System key validated)")
    
    genai.configure(api_key=api_key)
    try:
        print("[*] Transmitting ping to Google Generative AI mainframe...")
        models = []
        for m in genai.list_models():
            if 'generateContent' in m.supported_generation_methods:
                models.append(m.name.replace('models/', ''))
        
        if models:
            print(f"[+] Connection secure. Uplink fully established.")
            print(f"[+] Operational models: {', '.join(models[:4])} ...")
            print("[*] CORE STATUS: ONLINE AND AT YOUR SERVICE, BOSS ARUN")
        else:
            print("[!] Secure connection succeeded, but register returned 0 active text modules.")
            print("[*] CORE STATUS: DEGRADED (Offline backup online)")
    except Exception as e:
        err_code, err_msg = explain_gemini_error(e)
        print(f"[!] Warning: Mainframe diagnostics failed: {err_msg} ({err_code})")
        print("[*] CORE STATUS: DEGRADED (Offline backup online)")
    print("=" * 65)

# ==========================================
# MAIN EXECUTION
# ==========================================
if __name__ == '__main__':
    port = int(os.getenv('PORT', 5005))
    debug_mode = os.getenv('FLASK_ENV', 'development') == 'development'
    
    run_startup_diagnostics()
    
    app.run(host='0.0.0.0', port=port, debug=debug_mode)
