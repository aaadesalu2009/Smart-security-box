import os
import jwt
import bcrypt
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import Flask, request, jsonify
from flask_cors import CORS
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__, static_folder='static', static_url_path='')
CORS(app)

# Configuration
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()
JWT_SECRET = os.getenv("JWT_SECRET", "super-secret-key").strip()

USE_MOCK_DB = os.getenv("USE_MOCK_DB", "false").lower() == "true"

try:
    if USE_MOCK_DB:
        print("INFO: Starting in LOCAL DEMO MODE (Mock Database)")
        supabase = None
    else:
        supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY) if SUPABASE_URL and SUPABASE_KEY else None
except Exception as e:
    print(f"CRITICAL: Failed to initialize Supabase client: {e}")
    supabase = None

@app.before_request
def log_request_info():
    print(f"REQUEST: {request.method} {request.url} from {request.remote_addr}")

# Helper: Hash PIN/Password
def hash_secret(secret: str) -> str:
    return bcrypt.hashpw(secret.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

# Helper: Check Secret
def check_secret(secret: str, hashed: str) -> bool:
    return bcrypt.checkpw(secret.encode('utf-8'), hashed.encode('utf-8'))

# Helper: Supabase Execute with Retry
def supabase_execute(query):
    import time
    for i in range(3):
        try:
            return query.execute()
        except Exception as e:
            if "getaddrinfo failed" in str(e) or "ConnectError" in type(e).__name__:
                print(f"CRITICAL: Network/DNS failure. Cannot reach Supabase.")
                raise ConnectionError("Database connection failed. Please check your internet connection.")
            if "Server disconnected" in str(e) or "RemoteProtocolError" in str(e):
                print(f"Supabase error (attempt {i+1}): {e}. Retrying...")
                time.sleep(1)
                continue
            raise e
    return query.execute()

# Middleware: Admin JWT Authentication
def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        if not token or not token.startswith('Bearer '):
            return jsonify({"message": "Token is missing"}), 401
        
        try:
            token = token.split(" ")[1]
            data = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
            request.admin_id = data['admin_id']
        except Exception as e:
            return jsonify({"message": "Token is invalid", "error": str(e)}), 401
        return f(*args, **kwargs)
    return decorated

# Middleware: Device API Key Authentication
def device_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        api_key = request.headers.get('X-API-KEY')
        device_id = request.json.get('device_id')
        
        if not api_key or not device_id:
            return jsonify({"message": "Missing device_id or API key"}), 401
        
        # Verify device and API key
        res = supabase_execute(supabase.table("devices").select("*").eq("device_id", device_id).eq("api_key", api_key))
        
        if not res.data:
            return jsonify({"message": "Unauthorized device"}), 401
        
        request.device = res.data[0]
        return f(*args, **kwargs)
    return decorated

# --- Routes ---

@app.route('/', methods=['GET'])
def index():
    return app.send_static_file('login.html')

@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok", "timestamp": datetime.now().isoformat(), "db_connected": supabase is not None})

@app.errorhandler(Exception)
def handle_exception(e):
    # Pass through HTTP errors
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return e

    # Handle internal errors
    print(f"UNHANDLED ERROR: {e}")
    import traceback
    traceback.print_exc()
    
    msg = str(e)
    if "getaddrinfo failed" in msg or "ConnectionError" in type(e).__name__:
        msg = "Database connection failed. Please check your internet connection."
        
    return jsonify({
        "message": msg,
        "error": str(e)
    }), 500

# Admin Login
@app.route('/admin-login', methods=['POST'])
def admin_login():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({"message": "Missing credentials"}), 400
    
    if USE_MOCK_DB:
        if username.strip().lower() == "admin" and password.strip() == "password123":
            token = jwt.encode({"admin_id": 1, "exp": datetime.utcnow() + timedelta(hours=24)}, JWT_SECRET, algorithm="HS256")
            return jsonify({"token": token})
        return jsonify({"message": "Invalid mock credentials. Hint: use admin / password123"}), 401

    if not supabase:
        return jsonify({"message": "Database connection not initialized. Please check your .env and internet."}), 503
        
    try:
        res = supabase.table("admin_users").select("*").eq("username", username).execute()
    except Exception as e:
        return handle_exception(e)
    
    if not res.data or not check_secret(password, res.data[0]['password_hash']):
        return jsonify({"message": "Invalid credentials"}), 401
    
    token = jwt.encode({
        "admin_id": res.data[0]['id'],
        "exp": datetime.utcnow() + timedelta(hours=24)
    }, JWT_SECRET, algorithm="HS256")
    
    return jsonify({"token": token})

# Change Admin Password
@app.route('/change-password', methods=['POST'])
@admin_required
def change_password():
    data = request.json
    new_password = data.get('new_password')
    
    if not new_password:
        return jsonify({"message": "Missing new password"}), 400
    
    hashed_pw = hash_secret(new_password)
    
    supabase.table("admin_users").update({"password_hash": hashed_pw}).eq("id", request.admin_id).execute()
    
    return jsonify({"message": "Password changed successfully"})

# PIN Verification (Device)
@app.route('/verify-pin', methods=['POST'])
@device_required
def verify_pin():
    data = request.json
    device_id = data.get('device_id')
    pin = data.get('pin')
    
    device = request.device
    
    # Check if locked out
    if device['lockout_until']:
        lockout_time = datetime.fromisoformat(device['lockout_until'].replace('Z', '+00:00'))
        if datetime.now(timezone.utc) < lockout_time:
            return jsonify({
                "status": "locked",
                "message": "Device is locked. Unlock via Admin Dashboard.",
                "unlock": False,
                "lockout_time": int((lockout_time - datetime.now(lockout_time.tzinfo)).total_seconds())
            }), 403

    # Check Static PIN
    pin_res = supabase_execute(supabase.table("pins").select("pin_hash").eq("device_id", device_id))
    isValid = False
    
    if pin_res.data:
        for p in pin_res.data:
            if check_secret(pin, p['pin_hash']):
                isValid = True
                break
    
    # Check OTP if not valid yet
    if not isValid:
        otp_res = supabase_execute(supabase.table("otps").select("*").eq("device_id", device_id).eq("used", False))
        for otp in otp_res.data:
            expires_at = datetime.fromisoformat(otp['expires_at'].replace('Z', '+00:00'))
            if datetime.now(timezone.utc) < expires_at and check_secret(pin, otp['otp_hash']):
                isValid = True
                # Mark OTP as used
                supabase_execute(supabase.table("otps").update({"used": True, "used_at": datetime.now(timezone.utc).isoformat()}).eq("id", otp['id']))
                break

    # Log attempt and handle result
    if isValid:
        supabase_execute(supabase.table("devices").update({"failed_attempts": 0, "lockout_until": None}).eq("device_id", device_id))
        supabase_execute(supabase.table("logs").insert({
            "device_id": device_id,
            "event_type": "PIN_ATTEMPT",
            "result": "SUCCESS",
            "message": "Successful unlock"
        }))
        return jsonify({"status": "success", "message": "Access granted", "unlock": True, "lockout_time": 0})
    else:
        new_failed_attempts = device['failed_attempts'] + 1
        lockout_until = None
        status = "failure"
        message = "Invalid PIN"
        
        if new_failed_attempts >= 3:
            lockout_until = (datetime.now(timezone.utc) + timedelta(days=3650)).isoformat()
            status = "locked"
            message = "Too many failed attempts. Device is permanently locked until admin unlocks it."
        
        supabase_execute(supabase.table("devices").update({
            "failed_attempts": new_failed_attempts,
            "lockout_until": lockout_until
        }).eq("device_id", device_id))
        
        supabase_execute(supabase.table("logs").insert({
            "device_id": device_id,
            "event_type": "PIN_ATTEMPT",
            "result": "FAILURE" if status == "failure" else "LOCKED",
            "attempt_count": new_failed_attempts,
            "message": message
        }))
        
        return jsonify({
            "status": status,
            "message": message,
            "unlock": False,
            "lockout_time": 300 if lockout_until else 0
        }), 401

# Heartbeat (Device)
@app.route('/heartbeat', methods=['POST'])
@device_required
def heartbeat():
    device_id = request.json.get('device_id')
    print(f"DEBUG: Received heartbeat from {device_id}")
    
    # Update last seen
    try:
        supabase_execute(supabase.table("devices").update({
            "last_seen": datetime.now(timezone.utc).isoformat(),
            "is_online": True
        }).eq("device_id", device_id))
    except Exception as e:
        print(f"ERROR: Failed to update heartbeat in DB for {device_id}: {e}")
    
    # Check for active OTP
    has_otp = False
    otp_res = supabase_execute(supabase.table("otps").select("*").eq("device_id", device_id).eq("used", False))
    for otp in otp_res.data:
        expires_at = datetime.fromisoformat(otp['expires_at'].replace('Z', '+00:00'))
        if datetime.now(timezone.utc) < expires_at:
            has_otp = True
            break
            
    # Check if device is permanently locked
    is_locked = False
    device_res = supabase_execute(supabase.table("devices").select("failed_attempts").eq("device_id", device_id))
    if device_res.data and device_res.data[0]['failed_attempts'] >= 3:
        is_locked = True
        
    print(f"DEBUG: Heartbeat Response for {device_id} - has_otp: {has_otp}, is_locked: {is_locked}")
    return jsonify({"status": "ok", "has_otp": has_otp, "is_locked": is_locked})

@app.route('/logs', methods=['GET'])
@admin_required
def get_logs():
    if USE_MOCK_DB:
        return jsonify([
            {"id": 1, "device_id": "DEVICE_001", "event_type": "PIN_ATTEMPT", "result": "SUCCESS", "timestamp": (datetime.now() - timedelta(minutes=10)).isoformat(), "message": "Success"},
            {"id": 2, "device_id": "DEVICE_001", "event_type": "PIN_ATTEMPT", "result": "FAILURE", "timestamp": (datetime.now() - timedelta(hours=1)).isoformat(), "message": "Invalid PIN"},
            {"id": 3, "device_id": "DEVICE_001", "event_type": "PIN_ATTEMPT", "result": "LOCKED", "timestamp": (datetime.now() - timedelta(hours=2)).isoformat(), "message": "Too many attempts"},
        ])
    res = supabase_execute(supabase.table("logs").select("*").order("timestamp", desc=True).limit(100))
    return jsonify(res.data)

# Get Devices (Admin)
@app.route('/devices', methods=['GET'])
@admin_required
def get_devices():
    if USE_MOCK_DB:
        return jsonify([
            {"device_id": "DEVICE_001", "name": "Main Entrance", "is_online": True, "last_seen": datetime.now().isoformat(), "failed_attempts": 0}
        ])
    res = supabase_execute(supabase.table("devices").select("*"))
    return jsonify(res.data)

# Generate OTP (Admin)
@app.route('/generate-otp', methods=['POST'])
@admin_required
def generate_otp():
    try:
        data = request.json
        device_id = data.get('device_id')
        print(f"DEBUG: Generating OTP for device: {device_id}")
        
        if not device_id:
            return jsonify({"message": "Missing device_id"}), 400
        
        # Check if device is online
        device_res = supabase_execute(supabase.table("devices").select("*").eq("device_id", device_id))
        if not device_res.data:
            print(f"DEBUG: Device {device_id} not found")
            return jsonify({"message": "Device not found"}), 404
        
        device = device_res.data[0]
        last_seen = datetime.fromisoformat(device['last_seen'].replace('Z', '+00:00')) if device['last_seen'] else None
        
        # Increased tolerance to 3 minutes for slower networks/simulations
        if not last_seen or (datetime.now(timezone.utc) - last_seen).total_seconds() > 180:
            print(f"DEBUG: Device {device_id} is offline. Last seen: {last_seen}")
            return jsonify({"message": "Unable to generate OTP for an offline box"}), 400

        import random
        raw_otp = str(random.randint(100000, 999999))
        
        hashed_otp = hash_secret(raw_otp)
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=7)).isoformat()
        
        supabase_execute(supabase.table("otps").insert({
            "device_id": device_id,
            "otp_hash": hashed_otp,
            "expires_at": expires_at
        }))
        
        print(f"DEBUG: OTP generated successfully: {raw_otp}")
        return jsonify({"otp": raw_otp, "expires_at": expires_at})
    except Exception as e:
        print(f"ERROR in generate_otp: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"message": f"Internal Server Error: {str(e)}"}), 500

# Set Static PIN (Admin)
@app.route('/set-pin', methods=['POST'])
@admin_required
def set_pin():
    data = request.json
    device_id = data.get('device_id')
    pin = data.get('pin')
    
    if not device_id or not pin:
        return jsonify({"message": "Missing device_id or pin"}), 400
    
    hashed_pin = hash_secret(pin)
    
    # We store the plain_pin as well so the admin can 'check' it as requested.
    # In a typical high-security app, you would avoid storing plain text.
    data = {
        "device_id": device_id,
        "pin_hash": hashed_pin,
        "plain_pin": pin, 
        "updated_at": datetime.now().isoformat()
    }

    # Check if pin exists for device
    existing = supabase_execute(supabase.table("pins").select("*").eq("device_id", device_id))
    
    if existing.data:
        supabase_execute(supabase.table("pins").update(data).eq("device_id", device_id))
    else:
        supabase_execute(supabase.table("pins").insert(data))
        
    return jsonify({"message": "PIN set successfully"})

# Get Static PIN (Admin)
@app.route('/get-pin/<device_id>', methods=['GET'])
@admin_required
def get_pin(device_id):
    res = supabase_execute(supabase.table("pins").select("plain_pin").eq("device_id", device_id))
    
    if not res.data:
        return jsonify({"message": "No PIN set for this device"}), 404
        
    return jsonify({"pin": res.data[0].get("plain_pin", "Not stored")})

# Unlock Device (Admin)
@app.route('/unlock-device', methods=['POST'])
@admin_required
def unlock_device():
    data = request.json
    device_id = data.get('device_id')
    
    if not device_id:
        return jsonify({"message": "Missing device_id"}), 400
        
    try:
        supabase_execute(supabase.table("devices").update({
            "failed_attempts": 0,
            "lockout_until": None
        }).eq("device_id", device_id))
        
        supabase_execute(supabase.table("logs").insert({
            "device_id": device_id,
            "event_type": "DEVICE_UNLOCKED",
            "result": "SUCCESS",
            "message": "Admin unlocked device"
        }))
        return jsonify({"message": "Device unlocked successfully"})
    except Exception as e:
        return jsonify({"message": f"Failed to unlock: {str(e)}"}), 500

# Clear OTP (Admin)
@app.route('/clear-otp', methods=['POST'])
@admin_required
def clear_otp():
    data = request.json
    device_id = data.get('device_id')
    if not device_id:
        return jsonify({"message": "Missing device_id"}), 400
    
    try:
        supabase_execute(supabase.table("otps").update({"used": True}).eq("device_id", device_id).eq("used", False))
        return jsonify({"message": "OTP cleared successfully"})
    except Exception as e:
        return jsonify({"message": f"Failed to clear OTP: {str(e)}"}), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
