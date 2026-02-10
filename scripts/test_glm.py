import requests
import json

url = "http://localhost:11434/api/chat"
payload = {
    # If "amina" fails, we will know your Modelfile is broken.
    "model": "amina", 
    "messages": [{"role": "user", "content": "Amina, are you there? Say hello."}],
    "stream": True
}

print("⚡ Firing raw test at Ollama...")

try:
    with requests.post(url, json=payload, stream=True) as response:
        print(f"HTTP Status: {response.status_code}\n")
        
        for line in response.iter_lines():
            if line:
                data = json.loads(line)
                
                # Expose any hidden errors
                if "error" in data:
                    print(f"❌ FATAL OLLAMA ERROR: {data['error']}")
                    break
                
                # Print the raw token
                if "message" in data:
                    token = data["message"].get("content", "")
                    print(token, end="", flush=True)
                
                # Check for premature End-Of-Stream
                if data.get("done"):
                    print(f"\n\n🏁 Stream Complete. (Done Reason: {data.get('done_reason', 'unknown')})")

except Exception as e:
    print(f"❌ CONNECTION FAILURE: {e}")