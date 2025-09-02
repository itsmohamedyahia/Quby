# ai_processor.py

import database
import gemini_client
import json
import datetime
import random 
import re
import main_app
import threading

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
    """
    Updates the SRS data and triggers maturation logic if needed.
    """
    did_mature = database.update_learning_item_srs(item_id, rating)
    if did_mature:
        print(f"  -> Item {item_id} matured. Checking for synthesis partners in background...")
        threading.Thread(target=handle_maturation, args=(item_id,)).start()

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
        item_tags = set(database.get_tags_for_snippet(item['snippet_id']))
        partner_tags = set(database.get_tags_for_snippet(partner['partner_snippet_id']))
        union_tags = item_tags.union(partner_tags)
        tags_string = ", ".join(sorted(list(union_tags)))
        print(f"  -> Inherited tags for new item: {tags_string}")

        facts = (f"Card 1:\nQ: {item['question']}\nA: {item['answer']}\n\n"
                 f"Card 2:\nQ: {partner['question']}\nA: {partner['answer']}")
        prompt = config['synthesis_prompt'].format(facts=facts)
        
        client = gemini_client.initialize_client()
        if not client:
            print("  -> Failed to initialize Gemini client for synthesis. Aborting.")
            return
        
        ai_response = gemini_client.get_gemini_answer(client, model_name=config['model_name'], question_text=prompt)

        if not ai_response or "Error:" in ai_response:
             print(f"  -> Failed to get a synthesis response from AI.")
             return

        try:
            cleaned_response = ai_response.strip().replace("```json", "").replace("```", "").strip()
            sanitized_response = re.sub(r'[\x00-\x1f]', '', cleaned_response)
            qa_pair = json.loads(sanitized_response)

            if 'question' in qa_pair and 'answer' in qa_pair:
                new_content = f"Synthesized from items #{item['id']} and #{partner['id']}.\n\nQuestion: {qa_pair['question']}"
                new_snippet_id = database.add_snippet(new_content, tags=tags_string)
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