import socket
import database
import gemini_client
import json
import datetime
import random 
import re
import main_app
import threading

_is_online = False # A simple cache to avoid repeated checks within a single action
_job_processor_thread = None # Global handle to prevent multiple queue runners

def check_internet(host="8.8.8.8", port=53, timeout=3):
    """
    Check for internet connectivity by trying to connect to Google's DNS.
    Returns True if online, False otherwise.
    """
    global _is_online
    try:
        socket.setdefaulttimeout(timeout)
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect((host, port))
        _is_online = True
        return True
    except socket.error:
        _is_online = False
        return False

def _run_queue_processor():
    """The actual worker function that processes jobs, designed to be run in a thread."""
    global _job_processor_thread
    main_app.update_status_bar("🚀 Starting offline job queue processor...")
    
    print("🚀 Starting offline job queue processor...")
    conn = database.get_db_connection()
    cursor = conn.cursor()

    # Fetch all pending jobs, oldest first
    cursor.execute("SELECT * FROM job_queue WHERE status = 'pending' ORDER BY id ASC")
    jobs = cursor.fetchall()
    
    if not jobs:
        print("  -> Job queue is empty. Nothing to do.")
        conn.close()
        _job_processor_thread = None # Reset the handle
        return

    print(f"  -> Found {len(jobs)} pending job(s).")
    
    for job in jobs:
        # Mark job as running to prevent reprocessing
        cursor.execute("UPDATE job_queue SET status = 'running' WHERE id = ?", (job['id'],))
        conn.commit()
        
        try:
            job_type = job['job_type']
            payload = json.loads(job['payload'])
            print(f"  -> Running job #{job['id']}: {job_type}")

            # Dispatch to the correct function
            if job_type == 'PROCESS_CAPTURE':
                process_capture(
                    mode=payload['mode'],
                    context=payload['context'],
                    terms=payload.get('terms', ''),
                    tags=payload['tags']
                )
            elif job_type == 'HANDLE_MATURATION':
                # Note: handle_maturation is already threaded internally, but this is fine.
                handle_maturation(item_id=payload['item_id'])
            
            # Mark as completed
            cursor.execute("UPDATE job_queue SET status = 'completed' WHERE id = ?", (job['id'],))
            conn.commit()
            print(f"  -> Job #{job['id']} completed successfully.")

        except Exception as e:
            print(f"  -> FAILED to run job #{job['id']}: {e}")
            error_msg = str(e)
            cursor.execute("UPDATE job_queue SET status = 'failed', error_message = ? WHERE id = ?", (error_msg, job['id'],))
            conn.commit()

    conn.close()
    main_app.update_status_bar(f"✅ Job queue finished. {len(jobs)} job(s) processed.")  
    _job_processor_thread = None # Reset the handle when done

def process_job_queue():
    """Public function to safely trigger the queue processor in a background thread."""
    global _job_processor_thread
    if _job_processor_thread and _job_processor_thread.is_alive():
        print(" -> Job queue processor is already running.")
        return
    
    _job_processor_thread = threading.Thread(target=_run_queue_processor, daemon=True)
    _job_processor_thread.start()
    
def add_learning_item(snippet_id, qa_pair):
    """
    Adds a single Q&A pair to the learning_items table in the database.
    """
    conn = database.get_db_connection()
    cursor = conn.cursor()
    due_date = datetime.datetime.now()
    try:
        cursor.execute(
            """
            INSERT INTO learning_items (snippet_id, question, answer, item_type, srs_due_date)
            VALUES (?, ?, ?, ?, ?)
            """,
            (snippet_id, qa_pair['question'], qa_pair['answer'], 'atomic', due_date)
        )
        conn.commit()
        print(f"  -> Added learning item: {qa_pair['question']}")
    except Exception as e:
        print(f"  -> Database error while adding learning item: {e}")
    finally:
        conn.close()
        
def main_process_capture(mode, context, terms, tags):
    """Offline-aware entry point for processing new captures."""
    if check_internet():
        print("🌐 Online. Processing capture immediately and checking queue.")
        process_capture(mode, context, terms, tags)
        process_job_queue() # Trigger queue processing
    else:
        print("🔌 Offline. Queuing capture for later.")
        payload = {'mode': mode, 'context': context, 'terms': terms, 'tags': tags}
        database.add_job_to_queue('PROCESS_CAPTURE', payload)
        

def process_capture(mode, context, terms, tags):
    """The actual AI processing logic for a capture (the 'worker' function)."""
    
    print(f"🧠 Processing new capture: mode='{mode}', tags='{tags}'")
    
    # 1. Select the correct prompt from the config
    config = main_app.AI_CONFIG
    prompt_key = ""
    if mode == "learned":
        prompt_key = "learned_atomic"
    else:
        # For 'words' and 'questions' mode
        prompt_key = f"{mode}_{'with' if terms else 'no'}_terms"

    prompt_template = config.get("deconstruction_prompts", {}).get(prompt_key)

    if not prompt_template:
        print(f"  -> ERROR: No prompt found for key '{prompt_key}'. Aborting.")
        return

    # 2. Format the prompt with the user's content
    # The format() method will ignore extra keys, which is convenient.
    prompt = prompt_template.format(context=context, terms=terms)
    
    # 3. Call the AI
    client = gemini_client.initialize_client()
    if not client:
        print("  -> Failed to initialize Gemini client. Aborting.")
        return

    ai_response_text = gemini_client.get_gemini_answer(client, config['model_name'], prompt)

    if not ai_response_text or "Error:" in ai_response_text:
        print(f"  -> Failed to get a valid response from AI for capture.")
        return

    # 4. Process the response and save the new learning item(s)
    try:
        cleaned_response = ai_response_text.strip().replace("```json", "").replace("```", "").strip()
        sanitized_response = re.sub(r'[\x00-\x1f]', '', cleaned_response)
        
        data = json.loads(sanitized_response)

        # The AI can return a single object or a list of objects. We handle both.
        qa_pairs = data if isinstance(data, list) else [data]
        
        if not qa_pairs:
            print("  -> AI returned an empty list. Nothing to add.")
            return

        print(f"  -> AI generated {len(qa_pairs)} new learning item(s).")

        # 5. Create a new "source snippet" to link these cards to.
        # This gives us a permanent record of the original capture.
        snippet_content = f"Source for {len(qa_pairs)} card(s).\nContext: {context}\nTerms: {terms}"

        snippet_id = database.add_snippet(snippet_content, tags=tags, source_mode=mode)

        # 6. Save each Q&A pair to the database
        for pair in qa_pairs:
            if 'question' in pair and 'answer' in pair:
                add_learning_item(snippet_id, pair) # This function already exists
            else:
                print(f"  -> Skipping malformed pair from AI: {pair}")

    except json.JSONDecodeError:
        print(f"  -> Failed to parse JSON response from AI.")
        print(f"  -> Raw response was: {ai_response_text}")
    except Exception as e:
        print(f"  -> An unexpected error occurred during processing: {e}")
        
def process_snippet(snippet_id, snippet_content):
    """
    Takes a snippet, sends it to the AI for deconstruction,
    and saves the resulting Q&A pairs to the database.
    """
    config = main_app.AI_CONFIG
    print(f"🤖 Processing snippet ID: {snippet_id} with model {config['model_name']}...")
    client = gemini_client.initialize_client()
    if not client:
        print("  -> Failed to initialize Gemini client. Aborting.")
        return

    prompt = config['atomic_prompt'].format(text_snippet=snippet_content)
    ai_response_text = gemini_client.get_gemini_answer(client, config['model_name'], prompt)

    if not ai_response_text or "Error:" in ai_response_text:
        print(f"  -> Failed to get a valid response from AI for snippet {snippet_id}.")
        return

    try:
        cleaned_response = ai_response_text.strip().replace("```json", "").replace("```", "").strip()
        sanitized_response = re.sub(r'[\x00-\x1f]', '', cleaned_response)
        qa_pairs = json.loads(sanitized_response)
        
        if not isinstance(qa_pairs, list):
            print("  -> AI response was not a list. Aborting.")
            return

        print(f"  -> AI generated {len(qa_pairs)} Q&A pairs.")
        for pair in qa_pairs:
            if 'question' in pair and 'answer' in pair:
                add_learning_item(snippet_id, pair)
            else:
                print(f"  -> Skipping malformed pair: {pair}")

    except json.JSONDecodeError:
        print(f"  -> Failed to parse JSON response from AI.")
        print(f"  -> Raw response was: {ai_response_text}")
    except Exception as e:
        print(f"  -> An unexpected error occurred during processing: {e}")

def update_learning_item_srs(item_id, rating):
    """Offline-aware SRS update function."""
    did_mature = database.update_learning_item_srs(item_id, rating)
    if did_mature:
        if check_internet():
            print(f"🌐 Online. Handling maturation for item {item_id} immediately and checking queue.")
            handle_maturation(item_id)
            process_job_queue()
        else:
            print(f"🔌 Offline. Queuing maturation for item {item_id}.")
            payload = {'item_id': item_id}
            database.add_job_to_queue('HANDLE_MATURATION', payload)

def find_synthesis_partner(item_id, level):
    """Finds the best partner for a newly matured item."""
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT p.id, p.question, p.answer, p.snippet_id as partner_snippet_id FROM learning_items p
        WHERE p.id != ? AND p.status = 'mature' AND p.learning_level = ? AND EXISTS (
            SELECT 1 FROM snippet_tags st1
            JOIN snippet_tags st2 ON st1.tag_id = st2.tag_id
            WHERE st1.snippet_id = (SELECT snippet_id FROM learning_items WHERE id = ?)
            AND st2.snippet_id = p.snippet_id
        ) LIMIT 1
    """, (item_id, level, item_id))
    partner = cursor.fetchone()
    conn.close()
    if partner:
        print(f"  -> Found same-level partner {partner['id']} for item {item_id}.")
        return partner
    print(f"  -> No suitable partner found for item {item_id} yet.")
    return None

def handle_maturation(item_id):
    """
    The advanced autonomic synthesis trigger.
    It finds a partner, selects a mode-and-level-aware synthesis prompt,
    calls the AI, and schedules the new card with a configurable delay.
    """
    config = main_app.AI_CONFIG
    print(f"🎓 Handling maturation for item ID: {item_id}...")
    
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT s.source_mode FROM snippets s
        JOIN learning_items li ON s.id = li.snippet_id
        WHERE li.id = ?
    """, (item_id,))
    mode_result = cursor.fetchone()
    item_mode = mode_result['source_mode'] if mode_result else 'unknown'
    cursor.execute("SELECT * FROM learning_items WHERE id = ?", (item_id,))

    item = cursor.fetchone()
    conn.close()

    if not item:
        print(f"  -> ERROR: Could not find item {item_id} for maturation.")
        return

    # For now, synthesis is only supported for items from 'learned' or 'words' mode snippets
    # We can infer the mode from the tags of the source snippet
    source_tags = database.get_tags_for_snippet(item['snippet_id'])
    item_mode = "words" if "vocabulary" in source_tags else "learned"
    
    print(f"  -> Maturing item from source mode: '{item_mode}'")
    partner = find_synthesis_partner(item['id'], item['learning_level'])

    if partner:
        print(f"  -> Synthesizing item {item['id']} and partner {partner['id']}...")
        
        # 1. DETERMINE NEW LEVEL AND PROMPT
        # The new card's level is the highest of its parents.
        new_level = max(item['learning_level'], partner['learning_level']) + 1
        
        # Construct the specific prompt key (e.g., 'learned_level_3')
        prompt_key = f"{item_mode}_level_{new_level - 1}"
        synthesis_prompts = config.get("synthesis_prompts", {})
        prompt_template = synthesis_prompts.get(prompt_key, synthesis_prompts.get("default"))
        print(f"  -> Using synthesis prompt key: '{prompt_key}'")

        # 2. GET AND COMBINE TAGS
        item_tags = set(source_tags)
        partner_tags = set(database.get_tags_for_snippet(partner['partner_snippet_id']))
        union_tags = item_tags.union(partner_tags)
        tags_string = ", ".join(sorted(list(union_tags)))
        print(f"  -> Inherited tags for new item: {tags_string}")

        # 3. PREPARE FACTS AND CALL AI
        facts = (f"Card 1 (Level {item['learning_level']}):\nQ: {item['question']}\nA: {item['answer']}\n\n"
                 f"Card 2 (Level {partner['learning_level']}):\nQ: {partner['question']}\nA: {partner['answer']}")
        prompt = prompt_template.format(facts=facts)
        
        client = gemini_client.initialize_client()
        if not client: return
        
        ai_response = gemini_client.get_gemini_answer(client, model_name=config['model_name'], question_text=prompt)
        if not ai_response or "Error:" in ai_response:
             print(f"  -> Failed to get a synthesis response from AI.")
             return

        # 4. PROCESS RESPONSE AND SCHEDULE NEW ITEM
        try:
            cleaned_response = ai_response.strip().replace("```json", "").replace("```", "").strip()
            sanitized_response = re.sub(r'[\x00-\x1f]', '', cleaned_response)
            qa_pair = json.loads(sanitized_response)

            if 'question' in qa_pair and 'answer' in qa_pair:
                # 5. CALCULATE STAGGERED REVIEW DATE
                delay_schedule = config.get("synthesis_review_delay_days", {})
                # Look for specific level, fall back to default, final fallback is 1 day
                delay_days = int(delay_schedule.get(str(new_level), delay_schedule.get("default", "1")))
                next_due_date = datetime.datetime.now() + datetime.timedelta(days=delay_days)
                print(f"  -> New Level {new_level} card will be due in {delay_days} day(s) on {next_due_date.strftime('%Y-%m-%d')}.")

                # Create a new "synthesis snippet" to hold the new tags
                new_content = f"Synthesized from items #{item['id']} and #{partner['id']}.\n\nQuestion: {qa_pair['question']}"
                new_snippet_id = database.add_snippet(new_content, tags=tags_string)
                
                # 6. SAVE THE NEW CARD
                new_item_id = database.add_synthesized_learning_item(
                    snippet_id=new_snippet_id,
                    question=qa_pair['question'],
                    answer=qa_pair['answer'],
                    level=new_level,
                    due_date=next_due_date
                )
                print(f"  -> Created new Level {new_level} item with ID {new_item_id}.")

                # 7. ARCHIVE PARENTS
                database.archive_learning_item(item['id'], f"Synthesized into item #{new_item_id}")
                database.archive_learning_item(partner['id'], f"Synthesized into item #{new_item_id}")

        except Exception as e:
            print(f"  -> FAILED to process synthesis response: {e}")
                 
def run_synthesis_on_tag(tag):
    """
    Finds mature items for a tag, generates a synthesis question,
    and saves it as a new learning item.
    """
    config = main_app.AI_CONFIG
    print(f"🧬 Running synthesis for tag: '{tag}'...")
    
    mature_items = database.get_mature_items_by_tag(tag, limit=random.randint(2, 4))
    
    if len(mature_items) < 2:
        print(f"  -> Not enough mature items ({len(mature_items)}) found for tag '{tag}'. Synthesis skipped.")
        return None

    facts_text = ""
    for i, item in enumerate(mature_items):
        facts_text += f"Fact {i+1}:\nQ: {item['question']}\nA: {item['answer']}\n\n"
    
    prompt = config['synthesis_prompt'].format(facts=facts_text.strip())

    client = gemini_client.initialize_client()
    if not client:
        print("  -> Failed to initialize Gemini client for synthesis. Aborting.")
        return None
    
    # CORRECTED: Use the model from config, not a hardcoded value.
    ai_response_text = gemini_client.get_gemini_answer(client, config['model_name'], prompt)

    if not ai_response_text or "Error:" in ai_response_text:
        print(f"  -> Failed to get a synthesis response from AI for tag '{tag}'.")
        return None

    try:
        cleaned_response = ai_response_text.strip().replace("```json", "").replace("```", "").strip()
        sanitized_response = re.sub(r'[\x00-\x1f]', '', cleaned_response)
        qa_pair = json.loads(sanitized_response)

        if 'question' in qa_pair and 'answer' in qa_pair:
            conn = database.get_db_connection()
            cursor = conn.cursor()
            due_date = datetime.datetime.now()
            cursor.execute(
                """
                INSERT INTO learning_items (snippet_id, question, answer, item_type, srs_due_date)
                VALUES (?, ?, ?, ?, ?)
                """,
                (None, qa_pair['question'], qa_pair['answer'], 'synthesis', due_date)
            )
            conn.commit()
            conn.close()
            print(f"  -> Successfully created and saved a new synthesis question for tag '{tag}'!")
            return qa_pair
        else:
            print(f"  -> Malformed synthesis JSON from AI: {qa_pair}")
            return None
    except (json.JSONDecodeError, TypeError):
        print(f"  -> Failed to parse synthesis JSON response from AI.")
        print(f"  -> Raw response was: {ai_response_text}")
        return None