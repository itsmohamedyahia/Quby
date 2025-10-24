# ai_processor.py

import socket
import threading
import json
import re
import datetime
import random
import database
import gemini_client
import config_manager # Use config_manager for access to AI_CONFIG
import response_viewer_ui

status_callback = print
post_capture_callback = None 

_is_online = False
_job_processor_thread = None

# --- Core System Functions ---

def check_internet(host="8.8.8.8", port=53, timeout=3):
    """Checks for internet connectivity."""
    global _is_online
    try:
        socket.setdefaulttimeout(timeout)
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect((host, port))
        _is_online = True
        return True
    except socket.error:
        _is_online = False
        return False

def add_learning_item(snippet_id, qa_pair):
    """Adds a single Q&A pair and returns the new item's ID."""
    conn = database.get_db_connection()
    cursor = conn.cursor()
    due_date = datetime.datetime.now()
    new_item_id = None
    try:
        cursor.execute(
            "INSERT INTO learning_items (snippet_id, question, answer, item_type, srs_due_date) VALUES (?, ?, ?, ?, ?)",
            (snippet_id, qa_pair['question'], qa_pair['answer'], 'atomic', due_date)
        )
        new_item_id = cursor.lastrowid # <-- GET THE ID
        conn.commit()
        print(f"  -> Added learning item #{new_item_id}: {qa_pair['question']}")
    except Exception as e:
        print(f"  -> Database error while adding learning item: {e}")
    finally:
        conn.close()
    return new_item_id # <-- RETURN THE ID

# --- Capture Pipeline ---

def main_process_capture(mode, context, terms, tags, show_afterwards=False): 
    """Offline-aware entry point for processing new captures."""
    if check_internet():
        print("🌐 Online. Processing capture immediately and checking queue.")
        threading.Thread(
            target=process_capture,
            args=(mode, context, terms, tags, show_afterwards), 
            daemon=True
        ).start()
        process_job_queue()
    else:
        print("🔌 Offline. Queuing capture for later.")
        # Note: The "show afterwards" feature is online-only for simplicity.
        payload = {'mode': mode, 'context': context, 'terms': terms, 'tags': tags}
        database.add_job_to_queue('PROCESS_CAPTURE', payload)

def process_capture(mode, context, terms, tags, show_afterwards=False):
    """The actual AI processing logic for a capture (the 'worker' function)."""
    print(f"🧠 Processing new capture: mode='{mode}', tags='{tags}'")
    config = config_manager.AI_CONFIG # Use config_manager
    prompt_key = "learned_atomic" if mode == "learned" else f"{mode}_{'with' if terms else 'no'}_terms"
    prompt_template = config.get("deconstruction_prompts", {}).get(prompt_key)
    if not prompt_template:
        print(f"  -> ERROR: No prompt found for key '{prompt_key}'. Aborting.")
        return

    prompt = prompt_template.format(context=context, terms=terms)
    
    client = gemini_client.initialize_client()
    if not client: return

    ai_response_text = gemini_client.get_gemini_answer(client, config['model_name'], prompt)
    if not ai_response_text or "Error:" in ai_response_text: return

    try:
        cleaned_response = ai_response_text.strip().replace("```json", "").replace("```", "").strip()
        sanitized_response = re.sub(r'[\x00-\x1f]', '', cleaned_response)
        data = json.loads(sanitized_response)
        qa_pairs = data if isinstance(data, list) else [data]
        if not qa_pairs: return

        print(f"  -> AI generated {len(qa_pairs)} new learning item(s).")
        snippet_content = f"Source for {len(qa_pairs)} card(s).\nContext: {context}\nTerms: {terms}"
        snippet_id = database.add_snippet(snippet_content, tags=tags, source_mode=mode)
        
        # --- NEW: List to hold data for the card viewer ---
        newly_created_cards = []
        
        for pair in qa_pairs:
            if 'question' in pair and 'answer' in pair:
                # --- CHANGE: Capture the ID returned by the function ---
                new_item_id = add_learning_item(snippet_id, pair)
                if new_item_id:
                    # --- FIX: Add the tags to the data being passed to the viewer ---
                    newly_created_cards.append({
                        'id': new_item_id,
                        'question': pair['question'],
                        'answer': pair['answer'],
                        'tags': tags  # <-- This line is the fix
                    })

        # --- NEW: Check if the card viewer should be shown ---
        if show_afterwards and newly_created_cards and post_capture_callback:
            print(f"-> Triggering post-capture callback for {len(newly_created_cards)} new cards.")
            post_capture_callback(newly_created_cards)
            
    except Exception as e:
        print(f"  -> An unexpected error occurred during processing: {e}")
        print(f"  -> Raw AI response was: {ai_response_text}")

# --- Review & Maturation Pipeline ---

def update_learning_item_srs(item_id, rating):
    """Offline-aware SRS update function."""
    did_mature = database.update_learning_item_srs(item_id, rating)
    if did_mature:
        if check_internet():
            print(f"🌐 Online. Handling maturation for item {item_id} immediately and checking queue.")
            threading.Thread(target=handle_maturation, args=(item_id,), daemon=True).start()
            process_job_queue()
        else:
            print(f"🔌 Offline. Queuing maturation for item {item_id}.")
            payload = {'item_id': item_id}
            database.add_job_to_queue('HANDLE_MATURATION', payload)

def handle_maturation(item_id):
    """The advanced autonomic synthesis trigger."""
    config = config_manager.AI_CONFIG # Use config_manager
    print(f"🎓 Handling maturation for item ID: {item_id}...")
    
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT s.source_mode FROM snippets s JOIN learning_items li ON s.id = li.snippet_id WHERE li.id = ?", (item_id,))
    mode_result = cursor.fetchone()
    item_mode = mode_result['source_mode'] if mode_result else 'unknown'
    cursor.execute("SELECT * FROM learning_items WHERE id = ?", (item_id,))
    item = cursor.fetchone()
    conn.close()

    if not item: return
    
    print(f"  -> Maturing item from source mode: '{item_mode}'")
    
    partner = database.find_synthesis_partner(item['id'], item['learning_level'])

    if partner:
        print(f"  -> Synthesizing item {item['id']} and partner {partner['id']}...")
        
        new_level = max(item['learning_level'], partner['learning_level']) + 1
        prompt_key = f"{item_mode}_level_{new_level - 1}"
        synthesis_prompts = config.get("synthesis_prompts", {})
        prompt_template = synthesis_prompts.get(prompt_key, synthesis_prompts.get("default"))
        print(f"  -> Using synthesis prompt key: '{prompt_key}'")

        item_tags = set(database.get_tags_for_snippet(item['snippet_id']))
        partner_tags = set(database.get_tags_for_snippet(partner['snippet_id']))
        tags_string = ", ".join(sorted(list(item_tags.union(partner_tags))))
        print(f"  -> Inherited tags for new item: {tags_string}")

        facts = (f"Card 1 (Level {item['learning_level']}):\nQ: {item['question']}\nA: {item['answer']}\n\n"
                 f"Card 2 (Level {partner['learning_level']}):\nQ: {partner['question']}\nA: {partner['answer']}")
        prompt = prompt_template.format(facts=facts)
        
        client = gemini_client.initialize_client()
        if not client: return
        
        ai_response = gemini_client.get_gemini_answer(client, model_name=config['model_name'], question_text=prompt)
        if not ai_response or "Error:" in ai_response: return

        try:
            cleaned_response = ai_response.strip().replace("```json", "").replace("```", "").strip()
            sanitized_response = re.sub(r'[\x00-\x1f]', '', cleaned_response)
            qa_pair = json.loads(sanitized_response)

            if 'question' in qa_pair and 'answer' in qa_pair:
                delay_schedule = config.get("synthesis_review_delay_days", {})
                delay_days = int(delay_schedule.get(str(new_level), delay_schedule.get("default", "1")))
                next_due_date = datetime.datetime.now() + datetime.timedelta(days=delay_days)
                print(f"  -> New Level {new_level} card will be due in {delay_days} day(s).")

                new_content = f"Synthesized from items #{item['id']} and #{partner['id']}.\n\n{qa_pair['question']}"
                new_snippet_id = database.add_snippet(new_content, tags=tags_string, source_mode=f"synthesis_{item_mode}")
                
                new_item_id = database.add_synthesized_learning_item(
                    snippet_id=new_snippet_id, question=qa_pair['question'],
                    answer=qa_pair['answer'], level=new_level, due_date=next_due_date
                )
                print(f"  -> Created new Level {new_level} item with ID {new_item_id}.")

                database.archive_learning_item(item['id'], f"Synthesized into item #{new_item_id}")
                database.archive_learning_item(partner['id'], f"Synthesized into item #{new_item_id}")
        except Exception as e:
            print(f"  -> FAILED to process synthesis response: {e}")

# --- Job Queue Pipeline ---

def _run_queue_processor():
    """The actual worker function that processes jobs."""
    global _job_processor_thread
    status_callback("🚀 Starting offline job queue processor...") # Use the callback
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM job_queue WHERE status = 'pending' ORDER BY id ASC")
    jobs = cursor.fetchall()
    
    if not jobs:
        status_callback("Job queue is empty. Ready.") # Use the callback
        conn.close(); _job_processor_thread = None; return

    print(f"  -> Found {len(jobs)} pending job(s).")
    
    for job in jobs:
        cursor.execute("UPDATE job_queue SET status = 'running' WHERE id = ?", (job['id'],))
        conn.commit()
        try:
            job_type = job['job_type']; payload = json.loads(job['payload'])
            print(f"  -> Running job #{job['id']}: {job_type}")

            if job_type == 'PROCESS_CAPTURE':
                process_capture(mode=payload['mode'], context=payload['context'], terms=payload.get('terms', ''), tags=payload['tags'])
            elif job_type == 'HANDLE_MATURATION':
                handle_maturation(item_id=payload['item_id'])
            
            cursor.execute("UPDATE job_queue SET status = 'completed' WHERE id = ?", (job['id'],))
            conn.commit()
            print(f"  -> Job #{job['id']} completed successfully.")
        except Exception as e:
            print(f"  -> FAILED to run job #{job['id']}: {e}")
            cursor.execute("UPDATE job_queue SET status = 'failed', error_message = ? WHERE id = ?", (str(e), job['id'],))
            conn.commit()

    conn.close()
    status_callback(f"✅ Job queue finished. {len(jobs)} job(s) processed.") # Use the callback
    _job_processor_thread = None

def process_job_queue():
    """Safely triggers the queue processor in a background thread."""
    global _job_processor_thread
    if _job_processor_thread and _job_processor_thread.is_alive(): return
    _job_processor_thread = threading.Thread(target=_run_queue_processor, daemon=True)
    _job_processor_thread.start()


def get_initial_free_response(instructions, prompt):
    """Gets the first response for a new free mode conversation."""
    client = gemini_client.initialize_client()
    if not client: return "Error: Could not initialize AI client."
    
    # Use 'instructions' as the system_instruction
    return gemini_client.get_gemini_answer(client, config_manager.AI_CONFIG['model_name'], prompt, system_instruction=instructions)

def process_free_mode_continuation(payload):
    """Handles subsequent prompts in a conversation."""
    client = gemini_client.initialize_client()
    if not client: return None
    
    convo_id = payload['conversation_id']
    next_prompt_text = payload['next_prompt']
    terms = payload['terms']
    full_context = payload['full_context']
    
    final_prompt = ""
    ai_response = ""

    if not next_prompt_text and terms:
        # Explain terms mode
        prompt_template = config_manager.AI_CONFIG["free_mode_prompts"]["explain_terms"]
        final_prompt = prompt_template.format(terms=terms, context=full_context)
        raw_response = gemini_client.get_gemini_answer(client, config_manager.AI_CONFIG['model_name'], final_prompt)
        # Format the JSON response for better readability
        try:
            data = json.loads(raw_response)
            ai_response = "\n".join([f"- **{term}:** {explanation}" for term, explanation in data.items()])
        except Exception:
            ai_response = raw_response # Fallback to raw text
    else:
        # Regular continuation
        final_prompt = next_prompt_text # The context is implicitly handled by the model, but we pass it for our prompts
        # Here we just send the new prompt. A more advanced version would send the whole history.
        ai_response = gemini_client.get_gemini_answer(client, config_manager.AI_CONFIG['model_name'], final_prompt)
    
    # Save to DB
    database.add_free_message(convo_id, final_prompt, ai_response)
    return (final_prompt, ai_response)

def generate_cards_from_free_mode(payload):
    """Generates learning cards based on free mode conversation."""
    selected_text = payload['selected_text']
    full_context = payload['full_context']
    
    if selected_text:
        prompt_template = config_manager.AI_CONFIG["free_mode_prompts"]["generate_cards_from_selection"]
        prompt = prompt_template.format(snippets=selected_text, context=full_context)
    else:
        prompt_template = config_manager.AI_CONFIG["free_mode_prompts"]["generate_cards_from_all"]
        prompt = prompt_template.format(context=full_context)
    
    # Reuse the existing capture processing logic, but with our special prompt
    # Note: This is a simplified integration. We need a way to show the cards.
    # The post_capture_callback is perfect for this.
    print("Generating cards from free mode conversation...")
    threading.Thread(
        target=process_capture,
        args=("learned", prompt, "", "free_mode", True), # Mode, context, terms, tags, show_afterwards
        daemon=True
    ).start()
    
# --- Legacy / Manual Functions ---

def run_synthesis_on_tag(tag):
    """
    (Manual Trigger) Finds mature items for a tag, generates a synthesis question,
    and saves it as a new learning item.
    """
    config = config_manager.AI_CONFIG # Use config_manager
    print(f"🧬 Manually running synthesis for tag: '{tag}'...")
    
    # This requires a database function `get_mature_items_by_tag`
    mature_items = database.get_mature_items_by_tag(tag, limit=random.randint(2, 4))
    
    if len(mature_items) < 2:
        print(f"  -> Not enough mature items found for tag '{tag}'. Synthesis skipped.")
        return None

    facts_text = "".join(f"Fact {i+1}:\nQ: {item['question']}\nA: {item['answer']}\n\n" for i, item in enumerate(mature_items))
    
    # Use the default synthesis prompt for this manual action
    prompt = config.get("synthesis_prompts", {}).get("default", "").format(facts=facts_text.strip())
    if not prompt:
        print("  -> ERROR: Default synthesis prompt is not defined.")
        return None

    client = gemini_client.initialize_client()
    if not client: return None
    
    ai_response_text = gemini_client.get_gemini_answer(client, config['model_name'], prompt)
    if not ai_response_text or "Error:" in ai_response_text: return None

    try:
        cleaned_response = ai_response_text.strip().replace("```json", "").replace("```", "").strip()
        sanitized_response = re.sub(r'[\x00-\x1f]', '', cleaned_response)
        qa_pair = json.loads(sanitized_response)

        if 'question' in qa_pair and 'answer' in qa_pair:
            # Manually synthesized cards get the tag they were created from
            new_snippet_id = database.add_snippet(f"Manually synthesized from tag '{tag}'.", tags=tag, source_mode="manual_synthesis")
            database.add_synthesized_learning_item(
                snippet_id=new_snippet_id,
                question=qa_pair['question'],
                answer=qa_pair['answer'],
                level=1, # Manual cards start at level 1
                due_date=datetime.datetime.now()
            )
            print(f"  -> Successfully created a new synthesis question for tag '{tag}'!")
            return qa_pair
        return None
    except Exception as e:
        print(f"  -> Failed to parse manual synthesis response: {e}")
        return None

def start_new_free_conversation(instructions, prompt, master_window):
    """
    Handles the entire process of starting a new free mode conversation.
    This runs in a thread to keep the UI responsive.
    """
    def worker():
        full_prompt = f"{instructions}\n\n---\n\n{prompt}" if instructions else prompt
        
        # 1. Create conversation in DB
        convo_title = prompt[:50].strip() + "..." if len(prompt) > 50 else prompt.strip()
        convo_id = database.create_free_conversation(convo_title)
        
        # 2. Get AI response
        ai_response = get_initial_free_response(instructions, prompt)
        
        # 3. Save first message to DB
        database.add_free_message(convo_id, full_prompt, ai_response)
        
        # 4. Open viewer window on the main thread
        def open_viewer():
            viewer = response_viewer_ui.ResponseViewerWindow(master_window, convo_id, convo_title)
            viewer.add_message_to_display(full_prompt, ai_response)
        
        master_window.after(0, open_viewer)

    threading.Thread(target=worker, daemon=True).start()

def process_headless_free_prompt(instructions, prompt, tags):
    """
    Handles a headless 'free' mode capture. Gets a raw AI response,
    formats it into a single card, and triggers the card viewer.
    """
    print(f"🧠 Processing headless free prompt...")
    client = gemini_client.initialize_client()
    if not client: return

    # Get the raw text response from the AI
    ai_response_text = gemini_client.get_gemini_answer(client, config_manager.AI_CONFIG['model_name'], prompt, system_instruction=instructions)
    if not ai_response_text or "Error:" in ai_response_text: return

    # Create a snippet and a single learning item from the response
    snippet_content = f"Headless Free Mode Capture\nPrompt: {prompt}"
    snippet_id = database.add_snippet(snippet_content, tags=tags, source_mode="free_headless")

    # The "question" is the user's prompt, the "answer" is the AI's response
    qa_pair = {'question': prompt, 'answer': ai_response_text}
    new_item_id = database.add_learning_item(snippet_id, qa_pair)

    if new_item_id and post_capture_callback:
        # Package the single card into a list for the viewer
        card_to_show = [{
            'id': new_item_id,
            'question': qa_pair['question'],
            'answer': qa_pair['answer'],
            'tags': tags
        }]
        print(f"-> Triggering post-capture callback for 1 new headless free mode card.")
        post_capture_callback(card_to_show)
