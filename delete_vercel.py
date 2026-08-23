import os
if os.path.exists("vercel.json"):
    os.remove("vercel.json")
    print("Deleted vercel.json")
else:
    print("vercel.json not found")
