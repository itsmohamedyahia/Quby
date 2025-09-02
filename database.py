import sqlite3
import random
import datetime
import threading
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

    # Snippets Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS snippets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'pending' NOT NULL CHECK(status IN ('pending', 'processed', 'cancelled'))
    )
    """)
    print("Table 'snippets' is ready.")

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
    # Tags Tables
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

    # Learning Items Table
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

    # Archived Items Table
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
    
    conn.commit()
    conn.close()

def add_job_to_queue(job_type, payload):
    """Adds a new task to the offline job queue."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO job_queue (job_type, payload) VALUES (?, ?)",
            (job_type, json.dumps(payload)) # Ensure payload is a JSON string
        )
        conn.commit()
        job_id = cursor.lastrowid
        print(f"  -> Queued job #{job_id} ({job_type}) for later processing.")
        return job_id
    except Exception as e:
        print(f"  -> FAILED to queue job: {e}")
        return None
    finally:
        conn.close()

def add_synthesized_learning_item(snippet_id, question, answer, level, due_date):
    """Adds a newly synthesized learning item to the database with a specific level and due date."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO learning_items (snippet_id, question, answer, item_type, learning_level, srs_due_date)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (snippet_id, question, answer, 'synthesis', level, due_date)
        )
        new_item_id = cursor.lastrowid
        conn.commit()
        return new_item_id
    finally:
        conn.close()
               
def add_snippet(content, tags="", source_mode="unknown"):
    """Adds a new raw snippet and its tags to the database using the normalized schema."""
    conn = get_db_connection()
    cursor = conn.cursor()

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
    conn.close()
    print(f"Successfully added snippet with ID: {snippet_id} (Mode: {source_mode})")
    return snippet_id

def get_due_learning_items(limit=20):
    """Fetches learning items that are due for review."""
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.datetime.now()
    
    cursor.execute(
        """
        SELECT * FROM learning_items 
        WHERE srs_due_date <= ? AND status != 'archived'
        ORDER BY srs_due_date ASC
        LIMIT ?
        """,
        (now, limit)
    )
    items = cursor.fetchall()
    conn.close()
    
    if items:
        random.shuffle(items)
        
    print(f"Fetched {len(items)} due learning items.")
    return items

def get_due_card_count():
    """Efficiently counts the number of learning items due for review."""
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.datetime.now()
    cursor.execute(
        "SELECT COUNT(id) FROM learning_items WHERE srs_due_date <= ? AND status != 'archived'",
        (now,)
    )
    count = cursor.fetchone()[0]
    conn.close()
    return count

def update_learning_item_srs(item_id, rating):
    """
    Updates the SRS data for a learning item based on user feedback.
    Ratings: 1=Again, 2=Hard, 3=Good, 4=Easy.
    Returns True if the item matured during this update, False otherwise.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM learning_items WHERE id = ?", (item_id,))
    item = cursor.fetchone()
    if not item:
        conn.close()
        print(f"Error: Could not find learning item with ID {item_id} to update.")
        return False

    current_interval = item['srs_interval']
    ease_factor = item['srs_ease_factor']
    
    # --- Core SRS Logic ---
    if rating == 1: # Again
        new_interval = 1
        ease_factor = max(1.3, ease_factor - 0.2) 
    elif rating == 2: # Hard
        new_interval = max(1, int(current_interval * 1.2))
        ease_factor = max(1.3, ease_factor - 0.15)
    elif rating == 3: # Good
        new_interval = int(current_interval * ease_factor)
    elif rating == 4: # Easy
        new_interval = int(current_interval * ease_factor * 1.5)
        ease_factor += 0.15
    else:
        conn.close()
        return False
    
    new_interval = max(1, new_interval)
    next_due_date = datetime.datetime.now() + datetime.timedelta(days=new_interval)
    
    # --- Status Promotion Logic ---
    item_status = item['status']
    new_status = item_status
    maturity_date = item['maturity_date']
    did_mature = False

    # Promote to 'mature' if interval is high enough
    if new_interval >= 2 and item_status != 'mature': # Using a standard 21 days for maturity
        new_status = 'mature'
        maturity_date = datetime.datetime.now()
        did_mature = True
    elif item_status == 'new':
        new_status = 'learning'

    # Update the item in the database
    cursor.execute(
        """
        UPDATE learning_items
        SET srs_due_date = ?, srs_interval = ?, srs_ease_factor = ?, status = ?, maturity_date = ?
        WHERE id = ?
        """,
        (next_due_date, new_interval, ease_factor, new_status, maturity_date, item_id)
    )
    conn.commit()
    conn.close()

    if did_mature:
        print(f"  -> Item {item_id} has graduated to 'mature'!")
    print(f"Updated item {item_id}. New interval: {new_interval} days...")
    
    return did_mature

def archive_learning_item(item_id, reason=""):
    """Moves a learning item to the archive and deletes it from the active table."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM learning_items WHERE id = ?", (item_id,))
    item = cursor.fetchone()
    
    if not item:
        conn.close()
        return

    cursor.execute(
        """
        INSERT INTO archived_items (id, snippet_id, question, answer, item_type, learning_level, reason)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (item['id'], item['snippet_id'], item['question'], item['answer'], item['item_type'], item['learning_level'], reason)
    )
    
    cursor.execute("DELETE FROM learning_items WHERE id = ?", (item_id,))
    
    conn.commit()
    conn.close()
    print(f"  -> Archived item {item_id}. Reason: {reason}")

def delete_learning_items_by_ids(item_ids):
    """Deletes a list of learning items from the database by their IDs."""
    if not item_ids:
        return 0
    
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
    cursor.execute("""
        SELECT t.name FROM tags t
        JOIN snippet_tags st ON t.id = st.tag_id
        WHERE st.snippet_id = ?
    """, (snippet_id,))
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

if __name__ == '__main__':
    print("Initializing database...")
    create_tables()
    print("Database setup complete.")