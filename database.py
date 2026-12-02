# database.py
import sqlite3
import time

DB_NAME = "solver_bot.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users
                      (user_id INTEGER PRIMARY KEY, attempts INTEGER DEFAULT 1, is_banned INTEGER DEFAULT 0)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS contests
                      (code TEXT PRIMARY KEY, max_uses INTEGER, used INTEGER DEFAULT 0)''')
    conn.commit()
    conn.close()

def get_user_attempts(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT attempts, is_banned FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    
    if not row:
        cursor.execute("INSERT INTO users (user_id, attempts) VALUES (?, 1)", (user_id,))
        conn.commit()
        conn.close()
        return 1, 0
    
    conn.close()
    return row[0], row[1]

def deduct_attempt(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET attempts = attempts - 1 WHERE user_id = ? AND attempts > 0", (user_id,))
    conn.commit()
    conn.close()

def refund_attempt(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET attempts = attempts + 1 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def create_contest(codes: list):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    for code in codes:
        cursor.execute("INSERT OR IGNORE INTO contests (code, max_uses) VALUES (?, 1)", (code,))
    conn.commit()
    conn.close()

def redeem_contest(code, user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT max_uses, used FROM contests WHERE code = ?", (code,))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        return False, "الكود غير موجود."
    
    max_uses, used = row
    if used >= max_uses:
        conn.close()
        return False, "هذا الكود تم استهلاكه بالكامل."
        
    cursor.execute("UPDATE contests SET used = used + 1 WHERE code = ?", (code,))
    cursor.execute("UPDATE users SET attempts = attempts + 1 WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()
    return True, "تم إضافة محاولة بنجاح!"

init_db()
