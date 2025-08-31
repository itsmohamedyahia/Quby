import database
import gemini_client
import json
import datetime
import random 
import re
import main_app

def add_learning_item(snippet_id, qa_pair):
    """
    Adds a single Q&A pair to the learning_items table in the database.
    """
    conn = database.get_db_connection()
    cursor = conn.cursor()

    # New items are due for review immediately.
    due_date = datetime.datetime.now()

    try:
        cursor.execute(
            """
            INSERT INTO learning_items (snippet_id, question, answer, item_type, srs_due_date)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                snippet_id,
                qa_pair['question'],
                qa_pair['answer'],
                'atomic', # All items created in this phase are 'atomic'
                due_date
            )
        )
        conn.commit()
        print(f"  -> Added learning item: {qa_pair['question']}")
    except sqlite3.Error as e:
        print(f"  -> Database error while adding learning item: {e}")
    finally:
        conn.close()


def process_snippet(snippet_id, snippet_content):
    """

    Takes a snippet, sends it to the AI for deconstruction,
    and saves the resulting Q&A pairs to the database.
    """
    config = main_app.AI_CONFIG # Get the live config
    print(f"🤖 Processing snippet ID: {snippet_id} with model {config['model_name']}...")
    # ...

    # 1. Initialize the AI client
    client = gemini_client.initialize_client()
    if not client:
        print("  -> Failed to initialize Gemini client. Aborting.")
        return

    # 2. Format the prompt with the snippet's content
    prompt = config['atomic_prompt'].format(text_snippet=snippet_content)

    # 3. Get the AI's response
    ai_response_text = gemini_client.get_gemini_answer(client, config['model_name'], prompt)

    if not ai_response_text or "Error:" in ai_response_text:
        print(f"  -> Failed to get a valid response from AI for snippet {snippet_id}.")
        return

    # 4. Parse the JSON response from the AI
    try:
        # The AI might wrap the JSON in ```json ... ```, so we clean it up.
        cleaned_response = ai_response_text.strip().replace("```json", "").replace("```", "").strip()
        qa_pairs = json.loads(cleaned_response)
        
        if not isinstance(qa_pairs, list):
            print("  -> AI response was not a list. Aborting.")
            return

        print(f"  -> AI generated {len(qa_pairs)} Q&A pairs.")

        # 5. Save each Q&A pair to the database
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

def get_due_learning_items(limit=10):
    """
    Fetches learning items that are due for review.
    Due means their srs_due_date is in the past.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    now = datetime.datetime.now()
    
    # Fetch a limited number of cards that are due
    cursor.execute(
        """
        SELECT * FROM learning_items 
        WHERE srs_due_date <= ?
        ORDER BY srs_due_date ASC
        LIMIT ?
        """,
        (now, limit)
    )
    items = cursor.fetchall()
    conn.close()
    
    # Randomize the order to prevent memorizing the sequence
    if items:
        random.shuffle(items)
        
    print(f"Fetched {len(items)} due learning items.")
    return items

def update_learning_item_srs(item_id, rating):
    """
    Updates the SRS data for a learning item based on user feedback.
    Ratings: 1=Again, 2=Hard, 3=Good, 4=Easy
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # First, get the current state of the item
    cursor.execute("SELECT * FROM learning_items WHERE id = ?", (item_id,))
    item = cursor.fetchone()
    if not item:
        conn.close()
        return

    current_interval = item['srs_interval']
    ease_factor = item['srs_ease_factor']
    
    # --- Core SRS Logic ---
    if rating == 1: # Again
        # Show again in this session. We'll handle this in the UI.
        # For the DB, we reset its interval so it's due soon.
        new_interval = 1
    elif rating == 2: # Hard
        # Slightly increase the interval
        new_interval = max(1, int(current_interval * 1.2))
    elif rating == 3: # Good
        # This is the standard progression
        new_interval = int(current_interval * ease_factor)
        # Slightly increase ease factor if it's consistently good
        ease_factor += 0.05
    elif rating == 4: # Easy
        # Larger interval jump and increase ease factor
        new_interval = int(current_interval * ease_factor * 1.5)
        ease_factor += 0.15
    else: # Should not happen
        conn.close()
        return
    
    # Calculate the next due date
    next_due_date = datetime.datetime.now() + datetime.timedelta(days=new_interval)
    
    # Update the item in the database
    cursor.execute(
        """
        UPDATE learning_items
        SET srs_due_date = ?, srs_interval = ?, srs_ease_factor = ?, status = 'learning'
        WHERE id = ?
        """,
        (next_due_date, new_interval, ease_factor, item_id)
    )
    conn.commit()
    conn.close()
    
    print(f"Updated item {item_id}. New interval: {new_interval} days. Due: {next_due_date.strftime('%Y-%m-%d')}")




def find_synthesis_partner(item_id, level):
    """Finds the best partner for a newly matured item."""
    conn = database.get_db_connection()
    cursor = conn.cursor()
    
    # --- Priority 1: Same-Level, Same-Tag Match ---
    # This query finds another mature item of the same level that shares at least one tag.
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
    if partner:
        conn.close()
        print(f"  -> Found same-level partner {partner['id']} for item {item_id}.")
        return partner
        
    # --- Priority 2: Cross-Level Match (after 5 days) will be added later for simplicity ---
    # For now, we focus on the core inheritance logic.
    
    conn.close()
    print(f"  -> No suitable partner found for item {item_id} yet.")
    return None

def handle_maturation(item_id):
    """The main autonomic synthesis trigger."""
    
    config = main_app.AI_CONFIG
    print(f"🎓 Handling maturation for item ID: {item_id}...")
    conn = database.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM learning_items WHERE id = ?", (item_id,))
    item = cursor.fetchone()
    conn.close()

    if not item or not item['snippet_id']:
        print("  -> Item has no source snippet, cannot synthesize.")
        return

    partner = find_synthesis_partner(item['id'], item['learning_level'])

    if partner:
        print(f"  -> Synthesizing item {item['id']} and partner {partner['id']}...")
        
        # 1. GET AND COMBINE TAGS (The New Logic)
        item_tags = set(database.get_tags_for_snippet(item['snippet_id']))
        partner_tags = set(database.get_tags_for_snippet(partner['partner_snippet_id']))
        union_tags = item_tags.union(partner_tags)
        tags_string = ", ".join(sorted(list(union_tags)))
        print(f"  -> Inherited tags for new item: {tags_string}")

        # 2. Prepare facts for the AI
        facts = (f"Card 1:\nQ: {item['question']}\nA: {item['answer']}\n\n"
                 f"Card 2:\nQ: {partner['question']}\nA: {partner['answer']}")
        prompt = config['synthesis_prompt'].format(facts=facts)
        
        # 3. Call AI
        client = gemini_client.initialize_client()
        ai_response = gemini_client.get_gemini_answer(client, model_name=config['model_name'], question_text=prompt)

        
        # 4. Process response and save new item WITH TAGS
        try:
            qa_pair = json.loads(ai_response.strip().replace("```json", "").replace("```", "").strip())
            if 'question' in qa_pair and 'answer' in qa_pair:
                # Create a new "synthesis snippet" to hold the new tags
                new_content = f"Synthesized from items #{item['id']} and #{partner['id']}.\n\nQuestion: {qa_pair['question']}"
                new_snippet_id = database.add_snippet(new_content, tags_string=tags_string)
                
                new_level = item['learning_level'] + 1
                
                conn = database.get_db_connection()
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO learning_items (snippet_id, question, answer, item_type, learning_level, srs_due_date)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (new_snippet_id, qa_pair['question'], qa_pair['answer'], 'synthesis', new_level, datetime.datetime.now())
                )
                new_item_id = cursor.lastrowid
                conn.commit()
                conn.close()
                print(f"  -> Created new Level {new_level} item with ID {new_item_id}.")

                database.archive_learning_item(item['id'], f"Synthesized into item #{new_item_id}")
                database.archive_learning_item(partner['id'], f"Synthesized into item #{new_item_id}")

        except Exception as e:
            print(f"  -> FAILED to process synthesis response: {e}")
            
def run_synthesis_on_tag(tag):
    """
    Finds mature items for a tag, generates a synthesis question,
    and saves it as a new learning item.
    """
    print(f"🧬 Running synthesis for tag: '{tag}'...")
    
    # 1. Get 2-4 mature facts for the given tag
    mature_items = database.get_mature_items_by_tag(tag, limit=random.randint(2, 4))
    
    if len(mature_items) < 2:
        print(f"  -> Not enough mature items ({len(mature_items)}) found for tag '{tag}'. Synthesis skipped.")
        return None

    # 2. Format the facts for the prompt
    facts_text = ""
    for i, item in enumerate(mature_items):
        facts_text += f"Fact {i+1}:\nQ: {item['question']}\nA: {item['answer']}\n\n"
    
    prompt = SYNTHESIS_PROMPT.format(facts=facts_text.strip())

    # 3. Call the AI
    client = gemini_client.initialize_client()
    if not client: return None
    
    model_name = "gemini-1.5-flash" # Good for complex reasoning
    ai_response_text = gemini_client.get_gemini_answer(client, model_name, prompt)

    if not ai_response_text or "Error:" in ai_response_text:
        print(f"  -> Failed to get a synthesis response from AI for tag '{tag}'.")
        return None

    # 4. Parse the response and save the new item
    try:

        cleaned_response = ai_response_text.strip().replace("```json", "").replace("```", "").strip()
        # --- NEW: Sanitize the string to remove invalid control characters ---
        sanitized_response = re.sub(r'[\x00-\x1f]', '', cleaned_response)
        
        # Now, parse the sanitized string
        qa_pair = json.loads(sanitized_response)

        if 'question' in qa_pair and 'answer' in qa_pair:
            # We save the synthesis item without a snippet_id, as it's a meta-item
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
# We will create a main loop later to automatically find new snippets.
# For now, we will test it manually.