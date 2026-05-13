import os
import bcrypt
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

def create_admin(username, password):
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    
    if not url or not key:
        print("Error: SUPABASE_URL and SUPABASE_KEY must be set in .env")
        return

    supabase: Client = create_client(url, key)
    
    hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    
    data = {"username": username, "password_hash": hashed_pw}
    
    try:
        res = supabase.table("admin_users").insert(data).execute()
        print(f"Admin user {username} created successfully!")
    except Exception as e:
        print(f"Error creating admin: {e}")

if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3:
        username = sys.argv[1]
        password = sys.argv[2]
    else:
        username = input("Enter admin username: ")
        password = input("Enter admin password: ")
    create_admin(username, password)
