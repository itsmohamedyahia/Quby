import os
from google import genai
from google.genai import types
import config_manager

def initialize_client():
    """Initializes and returns the Gemini client using the genai.Client() method."""
    try:
        if "GEMINI_API_KEY" not in os.environ:
            print("🚨 FATAL ERROR: GEMINI_API_KEY environment variable not set.")
            print("Please set the environment variable and try again.")
            return None # Keep the robust error handling for the GUI app

        # REVERTED: Using the original genai.Client() initialization
        client = genai.Client()
        print("✅ Gemini Client initialized successfully.")
        return client

    except Exception as e:
        print(f"🚨 FATAL ERROR: Could not initialize Gemini Client. Error: {e}")
        return None # Keep the robust error handling for the GUI app

def get_gemini_answer(client, model_name, question_text, system_instruction=None):
    """Gets an answer from the Gemini API using the client.models.generate_content method."""
    try:
        # Check the setting to decide on the thinking config
        if config_manager.SETTINGS.get("disable_ai_thinking", False):
            thinking_config = types.ThinkingConfig(thinking_budget=0)
            print("🤖 AI 'thinking' has been disabled for this request.")
        else:
            thinking_config = None

        response = client.models.generate_content(
            model=f"models/{model_name}",
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                thinking_config=thinking_config # <-- ADD THIS
            ),
            contents=[question_text]
        )
        print(system_instruction)
        print(question_text)
        print(response.text)
        return response.text
    except Exception as e:
        print(f"🚨 An error occurred while calling the Gemini API: {e}")
        return f"Error: Could not retrieve an answer from the API. Details: {e}"