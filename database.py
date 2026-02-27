import sqlite3
from datetime import date
import os


class GameDB:
    def __init__(self):
        # Создаем базу в папке с ботом
        db_path = os.path.join(os.path.dirname(__file__), 'game.db')
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.cursor = self.conn.cursor()
        self.create_tables()

    def create_tables(self):
        self.cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                is_subscriber BOOLEAN DEFAULT 0,
                attempts_today INTEGER DEFAULT 0,
                last_attempt_date DATE,
                guessed_numbers TEXT DEFAULT '',
                hints_used INTEGER DEFAULT 0,
                total_attempts INTEGER DEFAULT 0,
                last_like_check DATE,
                last_repost_check DATE
            )
        ''')
        self.conn.commit()

    def get_user(self, user_id):
        today = date.today()
        self.cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        user = self.cursor.fetchone()

        if not user:
            self.cursor.execute('''
                INSERT INTO users (user_id, last_attempt_date, last_like_check, last_repost_check)
                VALUES (?, ?, ?, ?)
            ''', (user_id, today, today, today))
            self.conn.commit()
            return {
                'user_id': user_id,
                'is_subscriber': 0,
                'attempts_today': 0,
                'guessed_numbers': '',
                'hints_used': 0,
                'total_attempts': 0
            }

        # Сброс попыток если новый день
        if user[4] != str(today):
            self.cursor.execute('''
                UPDATE users 
                SET attempts_today = 0, last_attempt_date = ? 
                WHERE user_id = ?
            ''', (today, user_id))
            self.conn.commit()
            user = list(user)
            user[3] = 0

        return {
            'user_id': user[0],
            'is_subscriber': user[1],
            'attempts_today': user[2],
            'guessed_numbers': user[5] or '',
            'hints_used': user[6] or 0,
            'total_attempts': user[7] or 0
        }

    def add_attempt(self, user_id, number):
        user = self.get_user(user_id)
        new_attempts = user['attempts_today'] + 1
        guessed = user['guessed_numbers'] + str(number) + ','

        self.cursor.execute('''
            UPDATE users 
            SET attempts_today = ?, guessed_numbers = ?, total_attempts = total_attempts + 1
            WHERE user_id = ?
        ''', (new_attempts, guessed, user_id))
        self.conn.commit()

    def add_hint(self, user_id):
        self.cursor.execute('''
            UPDATE users 
            SET hints_used = hints_used + 1
            WHERE user_id = ?
        ''', (user_id,))
        self.conn.commit()

    def update_subscriber(self, user_id, is_sub):
        self.cursor.execute('UPDATE users SET is_subscriber = ? WHERE user_id = ?', (is_sub, user_id))
        self.conn.commit()

    def update_check(self, user_id, check_type):
        today = date.today()
        if check_type == 'like':
            self.cursor.execute('UPDATE users SET last_like_check = ? WHERE user_id = ?', (today, user_id))
        elif check_type == 'repost':
            self.cursor.execute('UPDATE users SET last_repost_check = ? WHERE user_id = ?', (today, user_id))
        self.conn.commit()