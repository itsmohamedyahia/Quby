import database
import gemini_client
import json
import datetime
import random # Add this to the top imports

# This is the prompt that instructs the AI to break down the snippet.
# Using JSON format for the output makes it reliable to parse.
ATOMIC_DECONSTRUCTION_PROMPT = """
Analyze the following text. Extract the 2-3 most critical, atomic facts.
For each fact, generate a single, precise Question and a concise Answer.
The question should be clear and test understanding of the core fact.

Present the output as a JSON array of objects, where each object has a "question" key and an "answer" key.

Example format:
[
    {{
        "question": "What is the capital of France?",
        "answer": "The capital of France is Paris."
    }},
    {{
        "question": "What is the main function of a CPU?",
        "answer": "The main function of a Central Processing Unit (CPU) is to execute instructions and perform calculations."
    }}
]

Now, analyze this text:
---
{text_snippet}
---
"""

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
    print(f"🤖 Processing snippet ID: {snippet_id}...")

    # 1. Initialize the AI client
    client = gemini_client.initialize_client()
    if not client:
        print("  -> Failed to initialize Gemini client. Aborting.")
        return

    # 2. Format the prompt with the snippet's content
    prompt = ATOMIC_DECONSTRUCTION_PROMPT.format(text_snippet=snippet_content)

    # 3. Get the AI's response
    # We will use the 'flash' model as it's fast and cheap for this kind of task.
    model_name = "gemini-1.5-flash"
    ai_response_text = gemini_client.get_gemini_answer(client, model_name, prompt)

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
# We will create a main loop later to automatically find new snippets.
# For now, we will test it manually.