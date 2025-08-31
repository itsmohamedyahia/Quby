import sqlite3
import random # Make sure 'import random' is at the top of your database.py file
import datetime
import ai_processor # Add this import at the top of database.py
import threading 

DATABASE_NAME = 'cognitive_forge.db'

def get_db_connection():
    """Establishes a connection to the database."""
    conn = sqlite3.connect(DATABASE_NAME)
    # This allows us to access columns by name (like a dictionary)
    conn.row_factory = sqlite3.Row
    return conn

def get_all_unique_tags():
    """Fetches a list of all unique tag names from the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM tags ORDER BY name")
    tags = [row['name'] for row in cursor.fetchall()]
    conn.close()
    return tags

def delete_learning_items_by_ids(item_ids):
    """Deletes a list of learning items from the database by their IDs."""
    if not item_ids:
        return 0
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # The `?` placeholder syntax expands to the number of items in the list,
    # which is a secure way to handle a variable number of inputs.
    placeholders = ', '.join('?' for _ in item_ids)
    query = f"DELETE FROM learning_items WHERE id IN ({placeholders})"
    
    cursor.execute(query, item_ids)
    
    deleted_count = cursor.rowcount
    conn.commit()
    conn.close()
    
    print(f"Deleted {deleted_count} learning items from the database.")
    return deleted_count

def get_due_learning_items(limit=20):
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


def create_tables():
    """Creates the necessary tables if they don't already exist."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # --- Snippets Table ---
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS snippets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'pending' NOT NULL CHECK(status IN ('pending', 'processed', 'cancelled'))
    )
    """)
    print("Table 'snippets' is ready.")

    # --- New Tags Tables ---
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

    conn.commit()
    conn.close()
def archive_learning_item(item_id, reason=""):
    """Moves a learning item to the archive and deletes it from the active table."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get the item to be archived
    cursor.execute("SELECT * FROM learning_items WHERE id = ?", (item_id,))
    item = cursor.fetchone()
    
    if not item:
        conn.close()
        return

    # Insert into archive table
    cursor.execute(
        """
        INSERT INTO archived_items (id, snippet_id, question, answer, item_type, learning_level, reason)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (item['id'], item['snippet_id'], item['question'], item['answer'], item['item_type'], item['learning_level'], reason)
    )
    
    # Delete from active table
    cursor.execute("DELETE FROM learning_items WHERE id = ?", (item_id,))
    
    conn.commit()
    conn.close()
    print(f"  -> Archived item {item_id}. Reason: {reason}")
    

def add_snippet(content, tags=""):
    """Adds a new raw snippet and its tags to the database using the normalized schema.

    Accepts tags as a comma-separated string (e.g. "tag1, tag2").
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # Add the snippet content first
    cursor.execute("INSERT INTO snippets (content) VALUES (?)", (content,))
    snippet_id = cursor.lastrowid

    # Now, handle the tags if they were provided
    if tags:
        # Split the string into a list of clean tag names
        tag_names = [tag.strip() for tag in tags.split(',') if tag.strip()]

        for tag_name in tag_names:
            # Ensure tag exists
            cursor.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (tag_name,))

            # Get the ID of the tag (whether it was new or existing)
            cursor.execute("SELECT id FROM tags WHERE name = ?", (tag_name,))
            tag_result = cursor.fetchone()

            if tag_result:
                # If your connection is using sqlite3.Row you can do tag_result['id'],
                # otherwise use index 0 which is universal.
                tag_id = tag_result[0] if isinstance(tag_result, tuple) else tag_result['id']
                # Link the snippet to the tag in the snippet_tags table
                cursor.execute(
                    "INSERT OR IGNORE INTO snippet_tags (snippet_id, tag_id) VALUES (?, ?)",
                    (snippet_id, tag_id)
                )

    conn.commit()
    conn.close()
    print(f"Successfully added snippet with ID: {snippet_id}")
    return snippet_id

def get_due_card_count():
    """Efficiently counts the number of learning items due for review."""
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.datetime.now()
    cursor.execute(
        "SELECT COUNT(id) FROM learning_items WHERE srs_due_date <= ?",
        (now,)
    )
    # fetchone() will return a tuple like (15,), so we get the first element
    count = cursor.fetchone()[0]
    conn.close()
    return count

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
        print(f"Error: Could not find learning item with ID {item_id} to update.")
        return

    current_interval = item['srs_interval']
    ease_factor = item['srs_ease_factor']
    
    # --- Core SRS Logic ---
    if rating == 1: # Again
        # Reset the interval. The card will be due again tomorrow.
        new_interval = 1
        # Slightly decrease the ease factor as it was forgotten
        ease_factor = max(1.3, ease_factor - 0.2) 
    elif rating == 2: # Hard
        # Slightly increase the interval
        new_interval = max(1, int(current_interval * 1.2))
        ease_factor = max(1.3, ease_factor - 0.15)
    elif rating == 3: # Good
        # This is the standard progression
        new_interval = int(current_interval * ease_factor)
    elif rating == 4: # Easy
        # Larger interval jump and slightly increase ease factor
        new_interval = int(current_interval * ease_factor * 1.5)
        ease_factor += 0.15
    else: # Should not happen
        conn.close()
        return
    
    # The minimum interval should be 1 day.
    new_interval = max(1, new_interval)

    # Calculate the next due date
    next_due_date = datetime.datetime.now() + datetime.timedelta(days=new_interval)
    
    # --- Status Promotion Logic ---
    item_status = item['status']
    new_status = item_status
    maturity_date = item['maturity_date']
    graduated_in_this_update = False

    if new_interval >= 2 and item_status != 'mature':
        new_status = 'mature'
        maturity_date = datetime.datetime.now()
        graduated_in_this_update = True
        print(f"  -> Item {item_id} has graduated to 'mature'!")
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

    # If the item just graduated, trigger the synthesis check in the background
    if graduated_in_this_update:
        threading.Thread(target=ai_processor.handle_maturation, args=(item_id,)).start()

    print(f"Updated item {item_id}. New interval: {new_interval} days...")
    
# --- We will add more functions here later, like add_learning_item, get_due_cards, etc. ---


# This part ensures that when you run this file directly, it sets up the database.
if __name__ == '__main__':
    print("Initializing database...")
    create_tables()
    print("Database setup complete.")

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

def get_tags_for_learning_item(item_id):
    """Retrieves all tags for a given learning item ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT s.tags FROM learning_items li
        LEFT JOIN (
            SELECT s_base.id, GROUP_CONCAT(t.name, ', ') as tags
            FROM snippets s_base
            JOIN snippet_tags st ON s_base.id = st.snippet_id
            JOIN tags t ON st.tag_id = t.id
            GROUP BY s_base.id
        ) s ON li.snippet_id = s.id
        WHERE li.id = ?
    """, (item_id,))
    result = cursor.fetchone()
    conn.close()
    if result and result['tags']:
        return [tag.strip() for tag in result['tags'].split(',')]
    return []

def archive_learning_item(item_id, reason=""):
    """Moves a learning item to the archive and deletes it from the active table."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get the item to be archived
    cursor.execute("SELECT * FROM learning_items WHERE id = ?", (item_id,))
    item = cursor.fetchone()

    if not item:
        conn.close()
        return

    # Insert into archive table
    cursor.execute(
        """
        INSERT INTO archived_items (id, snippet_id, question, answer, item_type, learning_level, reason)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (item['id'], item['snippet_id'], item['question'], item['answer'], item['item_type'], item['learning_level'], reason)
    )

    # Delete from active table
    cursor.execute("DELETE FROM learning_items WHERE id = ?", (item_id,))

    conn.commit()
    conn.close()
    print(f"  -> Archived item {item_id}. Reason: {reason}")
    
def get_all_learning_items_for_browser():
    """Fetches all learning items with their associated tags for the browser UI."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # This complex query joins learning_items with snippets and then with tags
    # GROUP_CONCAT is a handy SQL function to aggregate the tags into a single string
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