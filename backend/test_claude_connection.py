import os
from dotenv import dotenv_values
from anthropic import Anthropic

def main():
    # Load values from backend/.env directly
    script_dir = os.path.dirname(os.path.abspath(__file__))
    env_path = os.path.join(script_dir, ".env")
    env_vars = dotenv_values(env_path)
    
    api_key = env_vars.get("ANTHROPIC_API_KEY")
    model = env_vars.get("CLAUDE_MODEL") or "claude-3-haiku-20240307" # Fallback to config default if not in .env
    
    print("--- Claude API Configuration Test ---")
    print(f"Model configured: {model}")
    
    if not api_key:
        print("API Connection Status: FAILED (ANTHROPIC_API_KEY is missing or empty in backend/.env)")
        return
        
    print(f"API Key read: Found (length: {len(api_key)} characters)")
    print("Connecting to Anthropic API...")
    
    try:
        client = Anthropic(api_key=api_key)
        
        message = client.messages.create(
            model=model,
            max_tokens=1024,
            messages=[
                {"role": "user", "content": "Reply with: Claude connection successful."}
            ]
        )
        
        # Extract text response
        response_text = ""
        for content_block in message.content:
            if hasattr(content_block, 'text'):
                response_text += content_block.text
            else:
                response_text += str(content_block)
                
        print("\n--- Test Report ---")
        print(f"Model Used: {model}")
        print("API Connection Status: SUCCESSFUL")
        print(f"Response: {response_text.strip()}")
        print("Error: None")
        
    except Exception as e:
        print("\n--- Test Report ---")
        print(f"Model Used: {model}")
        print("API Connection Status: FAILED")
        print("Response: N/A")
        print(f"Error: {type(e).__name__} - {str(e)}")

if __name__ == "__main__":
    main()
