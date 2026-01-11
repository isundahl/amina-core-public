import os
import requests
from dotenv import load_dotenv

load_dotenv()

class LLMClient:
    def __init__(self):
        # We use the Oobabooga OpenAI-compatible API
        self.api_url = os.getenv("LLM_API_URL", "http://127.0.0.1:7860/v1/chat/completions")
        self.model_name = "local-model" # Oobabooga ignores this, but it's required by the API spec

    def chat(self, messages, temperature=0.7, max_tokens=2000):
        """
        Sends a standard chat request to the local model.
        """
        payload = {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "mode": "instruct", # Helps with Llama-3 instruction following
        }

        try:
            response = requests.post(self.api_url, json=payload, timeout=120)
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"].strip()
        except Exception as e:
            print(f"❌ LLM Error: {e}")
            return None