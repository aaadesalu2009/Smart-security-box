import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()
url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(url, key)

print("--- DEVICES ---")
devs = supabase.table("devices").select("*").execute()
print(devs.data)

print("\n--- LOGS ---")
logs = supabase.table("logs").select("*").limit(5).execute()
print(logs.data)
