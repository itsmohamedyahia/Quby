"""Quby Gemini AI client backed by shared `ai_core` transport and quota ledger."""
from __future__ import annotations

import os

from ai_core.keys import KeyPool, load_keys_from_env
from ai_core.transports.google import generate_google
import config_manager


def initialize_client():
    """Return a synchronized KeyPool populated from environment variables."""
    pool = KeyPool()
    load_keys_from_env(pool)
    if not pool.get_all("google") and not os.environ.get("GEMINI_API_KEY"):
        print("🚨 FATAL ERROR: GEMINI_API_KEY environment variable not set.")
        return None
    print("✅ Gemini KeyPool initialized via ai_core.")
    return pool


def get_gemini_answer(client, model_name, question_text, system_instruction=None):
    """Execute Gemini completion via `ai_core` with shared cross-app quota tracking."""
    pool = client if isinstance(client, KeyPool) else KeyPool()
    if not pool.get_all("google"):
        load_keys_from_env(pool)
    if not pool.get_all("google"):
        env_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if env_key:
            pool.set_all({"google": [env_key]})

    prompt = f"{system_instruction}\n\n{question_text}" if system_instruction else question_text
    thinking_level = "minimal" if config_manager.SETTINGS.get("disable_ai_thinking", False) else "medium"
    try:
        answer = generate_google(
            model=model_name,
            prompt=prompt,
            key_pool=pool,
            app_name="quby",
            thinking_level=thinking_level,
        )
        print(answer)
        return answer
    except Exception as exc:
        print(f"🚨 An error occurred while calling ai_core Gemini API: {exc}")
        return f"Error: Could not retrieve an answer from the API. Details: {exc}"
