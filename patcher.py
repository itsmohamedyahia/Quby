import os
import shutil
import textwrap  # <-- ADD THIS IMPORT

"""
Cognitive Forge Patcher (v1.1)
---------------------------------
This script automates the "Great Tag Refactor". It will:
1. Create backups of database.py and ai_processor.py.
2. Modify the database schema to normalize tags (using dedicated tables).
3. Update database functions to work with the new schema.
4. Update the AI processor to handle tag inheritance during synthesis.

**INSTRUCTIONS:**
1. Place this script in your project's root directory.
2. Run it using: python patcher.py
3. **CRITICAL:** After the script runs, DELETE your 'cognitive_forge.db' file.
4. Then, run 'python database.py' to create the new database.
"""

# ==============================================================================
# NEW CODE BLOCKS
# textwrap.dedent() is used to fix indentation issues.
# ==============================================================================

NEW_DB_CREATE_TABLES = textwrap.dedent(r'''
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
''')

NEW_DB_ADD_SNIPPET = textwrap.dedent(r'''
    def add_snippet(content, tags_string=""):
        """Adds a new raw snippet and its tags to the database."""
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Add the snippet content first
        cursor.execute("INSERT INTO snippets (content) VALUES (?)", (content,))
        snippet_id = cursor.lastrowid

        # Now, handle the tags
        if tags_string:
            tags = [tag.strip().lower() for tag in tags_string.split(',') if tag.strip()]
            for tag_name in tags:
                # Find the tag's ID, or create the tag if it doesn't exist
                cursor.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (tag_name,))
                cursor.execute("SELECT id FROM tags WHERE name = ?", (tag_name,))
                tag_result = cursor.fetchone()
                if tag_result:
                    tag_id = tag_result['id']
                    # Link the snippet to the tag
                    cursor.execute("INSERT OR IGNORE INTO snippet_tags (snippet_id, tag_id) VALUES (?, ?)", (snippet_id, tag_id))

        conn.commit()
        conn.close()
        print(f"Successfully added snippet with ID: {snippet_id}")
        return snippet_id
''')

DB_FUNCS_TO_ADD = textwrap.dedent(r'''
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
''')

NEW_AI_FIND_PARTNER = textwrap.dedent(r'''
    def find_synthesis_partner(item_id, level):
        """Finds the best partner for a newly matured item."""
        conn = database.get_db_connection()
        cursor = conn.cursor()
        
        # This query finds another mature item of the same level that shares at least one tag.
        cursor.execute("""
            SELECT p.id, p.question, p.answer, p.snippet_id as partner_snippet_id FROM learning_items p
            WHERE p.id != ? AND p.status = 'mature' AND p.learning_level = ? AND p.snippet_id IS NOT NULL AND EXISTS (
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
            
        # Priority 2 (Cross-Level Match) can be added here later.
        
        conn.close()
        print(f"  -> No suitable partner found for item {item_id} yet.")
        return None
''')

NEW_AI_HANDLE_MATURATION = textwrap.dedent(r'''
    def handle_maturation(item_id):
        """The main autonomic synthesis trigger."""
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
            facts = (f"Fact 1:\nQ: {item['question']}\nA: {item['answer']}\n\n"
                     f"Fact 2:\nQ: {partner['question']}\nA: {partner['answer']}")
            prompt = SYNTHESIS_PROMPT.format(facts=facts)

            # 3. Call AI
            client = gemini_client.initialize_client()
            ai_response = gemini_client.get_gemini_answer(client, model_name="gemini-1.5-flash", question_text=prompt)
            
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
''')

# ==============================================================================
# PATCHING LOGIC (Modified to handle file content better)
# ==============================================================================

def find_and_replace_func_robust(content, func_name, new_func_body):
    """A more robust way to find and replace a full function definition."""
    lines = content.split('\n')
    start_index = -1
    end_index = -1
    in_function = False
    
    # Find the start of the function
    for i, line in enumerate(lines):
        if line.strip().startswith(f"def {func_name}("):
            start_index = i
            in_function = True
            break
            
    if start_index == -1:
        print(f"    - WARNING: Could not find start of function '{func_name}'. Skipping replacement.")
        return content, False

    # Find the end of the function (the next line that is not indented)
    for i in range(start_index + 1, len(lines)):
        line = lines[i]
        if line.strip() == "": # Allow empty lines
            continue
        if not line.startswith((' ', '\t')):
            end_index = i
            break
    
    if end_index == -1: # Function goes to end of file
        end_index = len(lines)
        
    # Reconstruct the file content
    pre_func = '\n'.join(lines[:start_index])
    post_func = '\n'.join(lines[end_index:])
    
    # Ensure proper spacing
    if pre_func:
        pre_func += '\n\n'
    if post_func:
        post_func = '\n' + post_func
        
    new_content = pre_func + new_func_body.strip() + post_func
    return new_content, True


def patch_file(filename, patches):
    """Applies a series of patches to a file."""
    if not os.path.exists(filename):
        print(f"ERROR: File '{filename}' not found. Skipping.")
        return

    print(f"\n--- Patching {filename} ---")
    
    backup_name = filename + ".bak"
    if os.path.exists(backup_name):
        print(f"  - Backup '{backup_name}' already exists. Skipping backup creation.")
    else:
        shutil.copy(filename, backup_name)
        print(f"  - Backup created at {backup_name}")

    with open(filename, 'r', encoding='utf-8') as f:
        content = f.read()

    original_content = content
    
    for patch_type, name, new_code in patches:
        print(f"  - Applying patch: '{name}'")
        success = False
        if patch_type == 'replace_func':
            content, success = find_and_replace_func_robust(content, name, new_code)
        elif patch_type == 'append':
            # Avoid adding duplicate code blocks
            if new_code.strip() in content:
                print("    - Code block already exists. Skipping append.")
                success = True
            else:
                content += "\n\n" + new_code.strip()
                success = True
        elif patch_type == 'delete_func':
            content, success = find_and_replace_func_robust(content, name, "")
        
        if not success:
            print(f"    - FAILED to apply patch for '{name}'. Manual edit may be required.")
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(original_content)
            print(f"  - Patching failed. Original file '{filename}' has been restored.")
            return

    with open(filename, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print(f"--- Successfully patched {filename} ---")


def main():
    print("Starting Cognitive Forge Patcher (v1.1)...")

    # Define patches for database.py
    database_patches = [
        ('replace_func', 'create_tables', NEW_DB_CREATE_TABLES),
        ('replace_func', 'add_snippet', NEW_DB_ADD_SNIPPET),
        ('delete_func', 'get_mature_items_by_tag', ''),
        ('append', 'add_new_db_functions', DB_FUNCS_TO_ADD),
    ]
    patch_file('database.py', database_patches)

    # Define patches for ai_processor.py
    ai_processor_patches = [
        ('replace_func', 'find_synthesis_partner', NEW_AI_FIND_PARTNER),
        ('replace_func', 'handle_maturation', NEW_AI_HANDLE_MATURATION),
    ]
    patch_file('ai_processor.py', ai_processor_patches)

    print("\n==================================================")
    print("PATCHING COMPLETE!")
    print("\n**IMPORTANT NEXT STEPS:**")
    print("1. DELETE your old database file: 'cognitive_forge.db'")
    print("2. Run 'python database.py' to create the new database structure.")
    print("3. Run the main application as usual: 'python text_capturer.py'")
    print("==================================================")


if __name__ == '__main__':
    main()