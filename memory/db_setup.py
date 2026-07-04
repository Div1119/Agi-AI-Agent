import os
import sqlite3
import datetime

# Absolute path to the database file in the same directory as this script
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "farm.db")

def init_db():
    """
    Initializes the SQLite database and creates the farm_log and farm_analysis_log tables if they do not exist.
    """
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
        
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS farm_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day INTEGER,
            weather_data TEXT,
            crop_chosen TEXT,
            money_spent REAL,
            profit_earned REAL,
            decision_made TEXT,
            timestamp TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS farm_analysis_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT,
            file_type TEXT,
            analysis_type TEXT,
            notes TEXT,
            analysis_result TEXT,
            timestamp TEXT
        )
    """)
    conn.commit()
    conn.close()

def save_turn(day, weather, crop, money_spent, profit, decision):
    """
    Inserts a new record/turn into the farm_log table.
    """
    init_db()  # Ensure DB and table are initialized
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    timestamp = datetime.datetime.now().isoformat()
    cursor.execute("""
        INSERT INTO farm_log (day, weather_data, crop_chosen, money_spent, profit_earned, decision_made, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (day, weather, crop, money_spent, profit, decision, timestamp))
    conn.commit()
    conn.close()

def get_last_5_turns():
    """
    Returns the last 5 turns/records from the farm_log table, sorted by ID in descending order.
    The returned object is a list of dictionaries mapping column names to values.
    """
    init_db()  # Ensure DB and table are initialized
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, day, weather_data, crop_chosen, money_spent, profit_earned, decision_made, timestamp
        FROM farm_log
        ORDER BY id DESC
        LIMIT 5
    """)
    rows = cursor.fetchall()
    turns = [dict(row) for row in rows]
    conn.close()
    return turns

def save_analysis(filename, file_type, analysis_type, notes, analysis_result):
    """
    Saves an analysis report to the farm_analysis_log table.
    """
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    timestamp = datetime.datetime.now().isoformat()
    cursor.execute("""
        INSERT INTO farm_analysis_log (filename, file_type, analysis_type, notes, analysis_result, timestamp)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (filename, file_type, analysis_type, notes, analysis_result, timestamp))
    conn.commit()
    conn.close()

def get_analysis_history():
    """
    Retrieves all analysis logs sorted by id in descending order.
    """
    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, filename, file_type, analysis_type, notes, analysis_result, timestamp
        FROM farm_analysis_log
        ORDER BY id DESC
    """)
    rows = cursor.fetchall()
    history = [dict(row) for row in rows]
    conn.close()
    return history

def delete_analysis(analysis_id):
    """
    Deletes an analysis record by its ID.
    """
    init_db()
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM farm_analysis_log WHERE id = ?", (analysis_id,))
    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print(f"Database initialized at: {DB_PATH}")
