# database.py

import sqlite3
import random
import datetime
import threading 
import json # This was missing, needed for add_job_to_queue
import paths 

DATABASE_NAME = paths.DATABASE_PATH

def get_db_connection():
    """Establishes a connection to the database."""
    conn = sqlite3.connect(DATABASE_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def create_tables():
    """Creates the necessary tables if they don't already exist."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # --- Snippets Table (CORRECTED - ONLY ONE DEFINITION) ---
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS snippets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'pending' NOT NULL CHECK(status IN ('pending', 'processed', 'cancelled')),
        source_mode TEXT DEFAULT 'unknown' NOT NULL
    )
    """)
    print("Table 'snippets' is ready.")

    # --- Tags Tables ---
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tags (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE
    )
    """)
    print("Table 'tags' is ready.")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS snippet_tags (
        snippet_id INTEGER,
        tag_id INTEGER,
        PRIMARY KEY (snippet_id, tag_id),
        FOREIGN KEY (snippet_id) REFERENCES snippets (id) ON DELETE CASCADE,
        FOREIGN KEY (tag_id) REFERENCES tags (id) ON DELETE CASCADE
    )
    """)
    print("Table 'snippet_tags' is ready.")

    # --- Learning Items Table ---
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS learning_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snippet_id INTEGER,
        question TEXT NOT NULL,
        answer TEXT NOT NULL,
        item_type TEXT NOT NULL CHECK(item_type IN ('atomic', 'synthesis', 'variant')),
        learning_level INTEGER DEFAULT 1,
        maturity_date TIMESTAMP,
        srs_due_date TIMESTAMP NOT NULL,
        srs_interval INTEGER DEFAULT 1,
        srs_ease_factor REAL DEFAULT 2.5,
        status TEXT DEFAULT 'new' CHECK(status IN ('new', 'learning', 'mature')),
        FOREIGN KEY (snippet_id) REFERENCES snippets (id) ON DELETE CASCADE
    )
    """)
    print("Table 'learning_items' is ready.")

    # --- Archived Items Table ---
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS archived_items (
        id INTEGER,
        snippet_id INTEGER,
        question TEXT,
        answer TEXT,
        item_type TEXT,
        learning_level INTEGER,
        archived_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        reason TEXT
    )
    """)
    print("Table 'archived_items' is ready.")

    # --- Job Queue Table ---
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS job_queue (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_type TEXT NOT NULL CHECK(job_type IN ('PROCESS_CAPTURE', 'HANDLE_MATURATION')),
        payload TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'running', 'completed', 'failed')),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        error_message TEXT
    )
    """)
    print("Table 'job_queue' is ready.")
    
    # --- Job Queue Table ---
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS job_queue (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_type TEXT NOT NULL CHECK(job_type IN ('PROCESS_CAPTURE', 'HANDLE_MATURATION', 'PROCESS_FREE_PROMPT')),
        payload TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'running', 'completed', 'failed')),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        error_message TEXT
    )
    """)
    print("Table 'job_queue' is ready.")

    # --- NEW: Free Mode Tables ---
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS free_conversations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    print("Table 'free_conversations' is ready.")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS free_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id INTEGER NOT NULL,
        prompt TEXT NOT NULL,
        response TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (conversation_id) REFERENCES free_conversations (id) ON DELETE CASCADE
    )
    """)
    print("Table 'free_messages' is ready.")
    
    conn.commit()
    conn.close()

def create_free_conversation(title):
    """Creates a new conversation and returns its ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO free_conversations (title) VALUES (?)", (title,))
    convo_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return convo_id

def add_free_message(conversation_id, prompt, response):
    """Adds a message pair to a conversation."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO free_messages (conversation_id, prompt, response) VALUES (?, ?, ?)",
        (conversation_id, prompt, response)
    )
    conn.commit()
    conn.close()

def get_conversation_messages(conversation_id):
    """Retrieves all messages for a given conversation, oldest first."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT prompt, response FROM free_messages WHERE conversation_id = ? ORDER BY created_at ASC",
        (conversation_id,)
    )
    messages = cursor.fetchall()
    conn.close()
    return messages

def get_all_conversations():
    """Retrieves all conversations for the history browser."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, title, created_at FROM free_conversations ORDER BY created_at DESC")
    conversations = cursor.fetchall()
    conn.close()
    return conversations

def delete_conversation(conversation_id):
    """Deletes a conversation and all its messages."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM free_conversations WHERE id = ?", (conversation_id,))
    conn.commit()
    conn.close()

def add_snippet(content, tags="", source_mode="unknown"):
    """Adds a new raw snippet, its tags, and its source mode to the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO snippets (content, source_mode) VALUES (?, ?)", (content, source_mode))
        snippet_id = cursor.lastrowid

        if tags:
            tag_names = [tag.strip().lower() for tag in tags.split(',') if tag.strip()]
            for tag_name in tag_names:
                cursor.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (tag_name,))
                cursor.execute("SELECT id FROM tags WHERE name = ?", (tag_name,))
                tag_result = cursor.fetchone()
                if tag_result:
                    tag_id = tag_result['id']
                    cursor.execute(
                        "INSERT OR IGNORE INTO snippet_tags (snippet_id, tag_id) VALUES (?, ?)",
                        (snippet_id, tag_id)
                    )
        conn.commit()
        print(f"Successfully added snippet with ID: {snippet_id} (Mode: {source_mode})")
        return snippet_id
    finally:
        conn.close()

# --- NEW FUNCTION ---
def add_manual_learning_item(question, answer, tags):
    """
    Adds a learning item created manually, creating a corresponding snippet.
    Returns the ID of the new learning item.
    """
    # First, create a snippet for this manual card.
    snippet_content = f"Manually added card:\nQ: {question[:50]}..."
    snippet_id = add_snippet(snippet_content, tags, source_mode="manual")
    if not snippet_id:
        print("Failed to create a snippet for the manual card.")
        return None

    # Now, add the learning item and link it to the snippet.
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        due_date = datetime.datetime.now()
        cursor.execute(
            """INSERT INTO learning_items 
               (snippet_id, question, answer, item_type, srs_due_date) 
               VALUES (?, ?, ?, ?, ?)""",
            (snippet_id, question, answer, 'atomic', due_date)
        )
        new_item_id = cursor.lastrowid
        conn.commit()
        print(f"Successfully added manual learning item with ID: {new_item_id}")
        return new_item_id
    except Exception as e:
        print(f"Database error while adding manual learning item: {e}")
        return None
    finally:
        conn.close()

def get_due_learning_items(limit=20, sort_by="Due First"):
    """
    Fetches learning items that are due for review, with customizable sorting.
    sort_by options: 'Due First', 'Due Last', 'Group by Tags'
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.datetime.now()

    # --- CHANGE: Dynamic ORDER BY clause ---
    order_clause = "ORDER BY li.srs_due_date ASC" # Default: Oldest due first
    if sort_by == "Due Last":
        order_clause = "ORDER BY li.srs_due_date DESC"
    elif sort_by == "Group by Tags":
        # Order by the first tag alphabetically, then by due date.
        # This keeps cards with the same topic together.
        order_clause = "ORDER BY tags, li.srs_due_date ASC"

    # The main query needs to join with tags to be able to sort by them
    query = f"""
        SELECT
            li.*,
            s.tags
        FROM learning_items li
        LEFT JOIN (
            SELECT s_base.id, GROUP_CONCAT(t.name, ', ') as tags
            FROM snippets s_base
            JOIN snippet_tags st ON s_base.id = st.snippet_id
            JOIN tags t ON st.tag_id = t.id
            GROUP BY s_base.id
        ) s ON li.snippet_id = s.id
        WHERE li.srs_due_date <= ?
        {order_clause}
        LIMIT ?
    """
    
    cursor.execute(query, (now, limit))
    # --- END CHANGE ---
    
    items = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    # Randomization is only useful if not grouping by tags
    if items and sort_by != "Group by Tags":
        random.shuffle(items)
        
    print(f"Fetched {len(items)} due learning items, sorted by '{sort_by}'.")
    return items

def get_due_card_count():
    """Efficiently counts the number of learning items due for review."""
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.datetime.now()
    cursor.execute("SELECT COUNT(id) FROM learning_items WHERE srs_due_date <= ? AND status != 'archived'", (now,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def update_learning_item_srs(item_id, rating):
    """
    Updates SRS data. Returns True if the item matured, False otherwise.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM learning_items WHERE id = ?", (item_id,))
    item = cursor.fetchone()
    if not item:
        conn.close()
        print(f"Error: Could not find learning item with ID {item_id} to update.")
        return False

    current_interval, ease_factor = item['srs_interval'], item['srs_ease_factor']
    if rating == 1: new_interval, ease_factor = 1, max(1.3, ease_factor - 0.2)
    elif rating == 2: new_interval, ease_factor = max(1, int(current_interval * 1.2)), max(1.3, ease_factor - 0.15)
    elif rating == 3: new_interval = int(current_interval * ease_factor)
    elif rating == 4: new_interval, ease_factor = int(current_interval * ease_factor * 1.5), ease_factor + 0.15
    else: conn.close(); return False
    
    new_interval = max(1, new_interval)
    next_due_date = datetime.datetime.now() + datetime.timedelta(days=new_interval)
    
    item_status, new_status, maturity_date, did_mature = item['status'], item['status'], item['maturity_date'], False
    
    # Using a standard 21 days for maturity for consistency
    if new_interval >= 6 and item_status != 'mature':
        new_status, maturity_date, did_mature = 'mature', datetime.datetime.now(), True
    elif item_status == 'new':
        new_status = 'learning'

    cursor.execute(
        "UPDATE learning_items SET srs_due_date = ?, srs_interval = ?, srs_ease_factor = ?, status = ?, maturity_date = ? WHERE id = ?",
        (next_due_date, new_interval, ease_factor, new_status, maturity_date, item_id)
    )
    conn.commit()
    conn.close()
    if did_mature: print(f"  -> Item {item_id} has graduated to 'mature'!")
    print(f"Updated item {item_id}. New interval: {new_interval} days...")
    return did_mature

def find_synthesis_partner(item_id, level):
    """Finds the best partner for a newly matured item. Returns a dict-like Row object."""
    conn = get_db_connection() # This connection correctly uses conn.row_factory
    cursor = conn.cursor()
    
    # This query finds another mature item of the same level that shares at least one tag.
    cursor.execute("""
        SELECT p.id, p.question, p.answer, p.snippet_id, p.learning_level
        FROM learning_items p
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
        return partner # Returns a dict-like Row object
        
    print(f"  -> No suitable partner found for item {item_id} yet.")
    return None

def archive_learning_item(item_id, reason=""):
    """Moves a learning item to the archive table."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM learning_items WHERE id = ?", (item_id,))
    item = cursor.fetchone()
    if item:
        cursor.execute(
            "INSERT INTO archived_items (id, snippet_id, question, answer, item_type, learning_level, reason) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (item['id'], item['snippet_id'], item['question'], item['answer'], item['item_type'], item['learning_level'], reason)
        )
        cursor.execute("DELETE FROM learning_items WHERE id = ?", (item_id,))
        conn.commit()
        print(f"  -> Archived item {item_id}. Reason: {reason}")
    conn.close()

def delete_learning_items_by_ids(item_ids):
    """Deletes a list of learning items from the database by their IDs."""
    if not item_ids: return 0
    conn = get_db_connection()
    cursor = conn.cursor()
    placeholders = ', '.join('?' for _ in item_ids)
    query = f"DELETE FROM learning_items WHERE id IN ({placeholders})"
    cursor.execute(query, item_ids)
    deleted_count = cursor.rowcount
    conn.commit()
    conn.close()
    print(f"Deleted {deleted_count} learning items from the database.")
    return deleted_count

def get_all_learning_items_for_browser():
    """Fetches all learning items with their associated tags for the browser UI."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT 
            li.id,
            li.question,
            li.answer, -- <-- ADD THIS LINE
            li.learning_level,
            li.status,
            li.srs_due_date,
            li.srs_interval,
            s.tags
        FROM learning_items li
        LEFT JOIN (
            SELECT s_base.id, GROUP_CONCAT(t.name, ', ') as tags
            FROM snippets s_base
            JOIN snippet_tags st ON s_base.id = st.snippet_id
            JOIN tags t ON st.tag_id = t.id
            GROUP BY s_base.id
        ) s ON li.snippet_id = s.id
        ORDER BY li.id DESC
    """)
    items = cursor.fetchall()
    conn.close()
    return items

def get_tags_for_snippet(snippet_id):
    """Retrieves all tags for a given snippet ID."""
    if not snippet_id: return []
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT t.name FROM tags t JOIN snippet_tags st ON t.id = st.tag_id WHERE st.snippet_id = ?", (snippet_id,))
    tags = [row['name'] for row in cursor.fetchall()]
    conn.close()
    return tags

def get_all_unique_tags():
    """Fetches a list of all unique tag names from the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM tags ORDER BY name")
    tags = [row['name'] for row in cursor.fetchall()]
    conn.close()
    return tags

def add_synthesized_learning_item(snippet_id, question, answer, level, due_date):
    """Adds a newly synthesized learning item to the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO learning_items (snippet_id, question, answer, item_type, learning_level, srs_due_date) VALUES (?, ?, ?, ?, ?, ?)",
            (snippet_id, question, answer, 'synthesis', level, due_date)
        )
        new_item_id = cursor.lastrowid
        conn.commit()
        return new_item_id
    finally:
        conn.close()

def add_job_to_queue(job_type, payload):
    """Adds a new task to the offline job queue."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO job_queue (job_type, payload) VALUES (?, ?)", (job_type, json.dumps(payload)))
        conn.commit()
        job_id = cursor.lastrowid
        print(f"  -> Queued job #{job_id} ({job_type}) for later processing.")
        return job_id
    except Exception as e:
        print(f"  -> FAILED to queue job: {e}")
        return None
    finally:
        conn.close()

def update_learning_item_content(item_id, question, answer):
    """Updates the question and answer of a learning item."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE learning_items SET question = ?, answer = ? WHERE id = ?",
            (question, answer, item_id)
        )
        conn.commit()
        print(f"Updated content for learning item {item_id}.")
        return True
    except Exception as e:
        print(f"Failed to update learning item {item_id}: {e}")
        return False
    finally:
        conn.close()

def update_snippet_tags(snippet_id, new_tag_names):
    """Updates the tags associated with a snippet."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Delete existing tags for this snippet
        cursor.execute("DELETE FROM snippet_tags WHERE snippet_id = ?", (snippet_id,))

        # Add new tags
        if new_tag_names:
            tag_names = [tag.strip().lower() for tag in new_tag_names.split(',') if tag.strip()]
            for tag_name in tag_names:
                cursor.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (tag_name,))
                cursor.execute("SELECT id FROM tags WHERE name = ?", (tag_name,))
                tag_result = cursor.fetchone()
                if tag_result:
                    tag_id = tag_result['id']
                    cursor.execute(
                        "INSERT OR IGNORE INTO snippet_tags (snippet_id, tag_id) VALUES (?, ?)",
                        (snippet_id, tag_id)
                    )

        conn.commit()
        print(f"Updated tags for snippet {snippet_id}.")
        return True
    except Exception as e:
        print(f"Failed to update tags for snippet {snippet_id}: {e}")
        return False
    finally:
        conn.close()

def get_snippet_id_for_learning_item(item_id):
    """Retrieves the snippet_id associated with a learning item."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT snippet_id FROM learning_items WHERE id = ?", (item_id,))
        result = cursor.fetchone()
        return result['snippet_id'] if result else None
    finally:
        conn.close()

def get_learning_items_by_tags(tags_list, limit=100):
    """Fetches learning items that have ALL of the specified tags."""
    if not tags_list:
        return []
    conn = get_db_connection()
    cursor = conn.cursor()

    # Create placeholders for the query
    placeholders = ', '.join('?' for _ in tags_list)
    
    query = f"""
        SELECT li.*, s.tags
        FROM learning_items li
        LEFT JOIN (
            SELECT s_base.id, GROUP_CONCAT(t.name, ', ') as tags
            FROM snippets s_base
            JOIN snippet_tags st ON s_base.id = st.snippet_id
            JOIN tags t ON st.tag_id = t.id
            GROUP BY s_base.id
        ) s ON li.snippet_id = s.id
        WHERE li.snippet_id IN (
            SELECT st.snippet_id
            FROM snippet_tags st
            JOIN tags t ON st.tag_id = t.id
            WHERE t.name IN ({placeholders})
            GROUP BY st.snippet_id
            HAVING COUNT(DISTINCT t.name) = ?
        )
        ORDER BY li.srs_due_date ASC
        LIMIT ?
    """
    
    params = tags_list + [len(tags_list), limit]
    cursor.execute(query, params)
    items = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return items

def get_learning_items_by_creation_date(start_date, end_date, limit=100):
    """Fetches learning items created within a specific date range."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Adjust end_date to be inclusive of the entire day
    end_datetime = datetime.datetime.combine(end_date, datetime.time.max)

    query = """
        SELECT li.*, s.tags
        FROM learning_items li
        JOIN snippets snip ON li.snippet_id = snip.id
        LEFT JOIN (
            SELECT s_base.id, GROUP_CONCAT(t.name, ', ') as tags
            FROM snippets s_base
            JOIN snippet_tags st ON s_base.id = st.snippet_id
            JOIN tags t ON st.tag_id = t.id
            GROUP BY s_base.id
        ) s ON li.snippet_id = s.id
        WHERE snip.created_at BETWEEN ? AND ?
        ORDER BY snip.created_at ASC
        LIMIT ?
    """
    
    cursor.execute(query, (start_date, end_datetime, limit))
    items = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return items

if __name__ == '__main__':
    print("Initializing database...")
    create_tables()
    print("Database setup complete.")