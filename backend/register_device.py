import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

def register_device(device_id, name, api_key):
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    
    if not url or not key:
        print("Error: SUPABASE_URL and SUPABASE_KEY must be set in .env")
        return

    supabase: Client = create_client(url, key)
    
    data = {
        "device_id": device_id,
        "name": name,
        "api_key": api_key
    }
    
    try:
        res = supabase.table("devices").insert(data).execute()
        print(f"Device {device_id} registered successfully!")
    except Exception as e:
        print(f"Error registering device: {e}")

if __name__ == "__main__":
    import sys
    if len(sys.argv) == 4:
        device_id = sys.argv[1]
        name = sys.argv[2]
        api_key = sys.argv[3]
    else:
        device_id = input("Enter device ID (e.g., DEVICE_001): ")
        name = input("Enter device name (e.g., Main Entrance): ")
        api_key = input("Enter API Key for this device: ")
    register_device(device_id, name, api_key)
