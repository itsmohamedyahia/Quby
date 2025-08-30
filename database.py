import sqlite3
import datetime

DATABASE_NAME = 'cognitive_forge.db'

def get_db_connection():
    """Establishes a connection to the database."""
    conn = sqlite3.connect(DATABASE_NAME)
    # This allows us to access columns by name (like a dictionary)
    conn.row_factory = sqlite3.Row
    return conn

def create_tables():
    """Creates the necessary tables if they don't already exist."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # --- Snippets Table ---
    # Stores the raw text you capture.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS snippets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        tags TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'pending' NOT NULL CHECK(status IN ('pending', 'processed', 'cancelled'))
    )
    ''')
    print("Table 'snippets' is ready.")

    # --- Learning Items Table ---
    # Stores the AI-generated Q&A pairs for SRS.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS learning_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snippet_id INTEGER,
        question TEXT NOT NULL,
        answer TEXT NOT NULL,
        item_type TEXT NOT NULL CHECK(item_type IN ('atomic', 'synthesis', 'variant')),
        srs_due_date TIMESTAMP NOT NULL,
        srs_interval INTEGER DEFAULT 1,
        srs_ease_factor REAL DEFAULT 2.5,
        status TEXT DEFAULT 'new' CHECK(status IN ('new', 'learning', 'mature')),
        FOREIGN KEY (snippet_id) REFERENCES snippets (id) ON DELETE CASCADE
    )
    ''')
    print("Table 'learning_items' is ready.")

    conn.commit()
    conn.close()

def add_snippet(content, tags=""):
    """Adds a new raw snippet to the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO snippets (content, tags) VALUES (?, ?)",
        (content, tags)
    )
    new_id = cursor.lastrowid
    conn.commit()
    conn.close()
    print(f"Successfully added snippet with ID: {new_id}")
    return new_id # Return the ID so we can use it later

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
# --- We will add more functions here later, like add_learning_item, get_due_cards, etc. ---

# This part ensures that when you run this file directly, it sets up the database.
if __name__ == '__main__':
    print("Initializing database...")
    create_tables()
    print("Database setup complete.")