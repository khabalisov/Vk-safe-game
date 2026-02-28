import vk_api
from vk_api.longpoll import VkLongPoll, VkEventType
from vk_api.utils import get_random_id
import sqlite3
import datetime
import threading
import time
import re

# Конфигурация
TOKEN = "vk1.a.0euN8jV1vl33Ez4XURp9fO1HbXcn1LUmKbu03e2WqRf9LwWB-m3Qfn9jsink_KK4vRqoFgq0oS5e-AYteFGt7Kh9dn5DZ9u-T13fo6con8LT_G-HSkB6V-ErmLlaT0z5YD8n9H0V5f5sJCqYfYTqx8f66OoXTYGZFVefIDPB8yLa-fdPK4eoK6w9hmWfmxLQXTV3Rt8LVYg-0t76fSjVaA"
GROUP_ID = "195388835"
POST_ID = "18488"  # ID поста, под которым идет игра
SECRET_CODE = "3461695"  # Загаданный код (7 цифр)

# Инициализация бота
vk_session = vk_api.VkApi(token=TOKEN)
vk = vk_session.get_api()
longpoll = VkLongPoll(vk_session)

# База данных
def init_db():
    conn = sqlite3.connect('game.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY,
                  attempts INTEGER DEFAULT 0,
                  total_attempts INTEGER DEFAULT 0,
                  last_attempt_date TEXT,
                  is_subscriber INTEGER DEFAULT 0,
                  guessed_numbers TEXT DEFAULT '',
                  last_hint_use TEXT,
                  hint_attempts_count INTEGER DEFAULT 0,
                  likes_count INTEGER DEFAULT 0)''')
    conn.commit()
    conn.close()

init_db()

# Функции для работы с БД
def get_user_data(user_id):
    conn = sqlite3.connect('game.db')
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    data = c.fetchone()
    conn.close()
    return data

def update_user_data(user_id, **kwargs):
    conn = sqlite3.connect('game.db')
    c = conn.cursor()
    
    # Проверяем существует ли пользователь
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    if c.fetchone() is None:
        c.execute("INSERT INTO users (user_id) VALUES (?)", (user_id,))
    
    for key, value in kwargs.items():
        c.execute(f"UPDATE users SET {key} = ? WHERE user_id = ?", (value, user_id))
    
    conn.commit()
    conn.close()

def reset_daily_attempts():
    while True:
        now = datetime.datetime.now()
        tomorrow = now.replace(hour=0, minute=0, second=1) + datetime.timedelta(days=1)
        sleep_seconds = (tomorrow - now).seconds
        time.sleep(sleep_seconds)
        
        conn = sqlite3.connect('game.db')
        c = conn.cursor()
        c.execute("UPDATE users SET attempts = 0, guessed_numbers = ''")
        conn.commit()
        conn.close()
        
        # Пост в группу о сбросе попыток
        try:
            vk.wall.createComment(
                owner_id=f"-{GROUP_ID}",
                post_id=POST_ID,
                message="🔄 Попытки всех игроков сброшены! Новый день - новые попытки! Удачи! 🍀"
            )
        except:
            pass

# Запуск сброса попыток в отдельном потоке
threading.Thread(target=reset_daily_attempts, daemon=True).start()

def check_subscription(user_id):
    try:
        members = vk.groups.isMember(group_id=GROUP_ID, user_id=user_id)
        return members == 1
    except:
        return False

def check_like_on_post(user_id):
    """Проверяет, поставил ли пользователь лайк на пост с игрой"""
    try:
        likes = vk.likes.getList(
            type='post', 
            owner_id=f"-{GROUP_ID}", 
            item_id=POST_ID,
            filter='likes'
        )
        return user_id in likes['items']
    except:
        return False

def get_daily_attempts(user_id):
    """Рассчитывает доступные попытки для пользователя"""
    base_attempts = 3
    subscriber_bonus = 7 if check_subscription(user_id) else 0
    like_bonus = 5 if check_like_on_post(user_id) else 0
    
    return base_attempts + subscriber_bonus + like_bonus

def post_comment(message):
    """Публикует комментарий от имени группы"""
    try:
        vk.wall.createComment(
            owner_id=f"-{GROUP_ID}",
            post_id=POST_ID,
            message=message,
            from_group=1
        )
    except Exception as e:
        print(f"Ошибка при публикации комментария: {e}")

def send_private_message(user_id, message):
    """Отправляет личное сообщение пользователю"""
    try:
        vk.messages.send(
            user_id=user_id,
            random_id=get_random_id(),
            message=message
        )
    except Exception as e:
        print(f"Ошибка при отправке личного сообщения: {e}")

# Функция для создания поста с игрой
def create_game_post():
    post_text = """
🔐 ИГРА "ОТГАДАЙ КОД ОТ СЕЙФА" 🔐

Я загадал код из 7 цифр. Сможете отгадать?

Правила игры:
• Пишите свои варианты в комментарии к этому посту
• У вас есть 3 попытки в день
• Подписчики группы получают +7 попыток
• Поставьте лайк этому посту и получите +5 попыток
• Попытки обновляются каждый день

Как играть:
• Пишите 7 цифр в комментарий - это ваша попытка
• Напишите "!попытки" в комментарий - узнаете свои попытки
• После 50 попыток доступна команда "!шанс XXXXXXX" - подсказка

Удачи! 🍀
    """
    
    vk.wall.post(
        owner_id=f"-{GROUP_ID}",
        from_group=1,
        message=post_text
    )

# Функция для проверки комментариев
def process_comment(user_id, text):
    text_lower = text.lower().strip()
    
    # Проверяем команду "!попытки"
    if text_lower == "!попытки":
        user_data = get_user_data(user_id)
        if user_data and user_data[5]:  # guessed_numbers
            guessed = user_data[5].split(',')
            attempts_list = ', '.join(guessed[-10:])  # Показываем последние 10 попыток
            response = f"📊 Ваши последние попытки: {attempts_list}"
        else:
            response = "📊 У вас пока нет попыток"
        
        # Отвечаем в комментарии
        post_comment(f"[id{user_id}|Пользователь], {response}")
        return
    
    # Проверяем команду "!шанс"
    if text_lower.startswith("!шанс"):
        user_data = get_user_data(user_id)
        if not user_data:
            post_comment(f"[id{user_id}|Пользователь], сначала начните игру - отправьте свой вариант кода из 7 цифр")
            return
        
        total_attempts = user_data[2]  # total_attempts
        hint_attempts = user_data[7] if len(user_data) > 7 else 0
        
        if total_attempts >= 50 and hint_attempts < 1:
            # Можно использовать подсказку
            parts = text.split()
            if len(parts) > 1 and parts[1].isdigit() and len(parts[1]) == 7:
                guess = parts[1]
                if guess == SECRET_CODE:
                    response = f"[id{user_id}|Пользователь], 🎉 Поздравляю! Вы угадали код! 🎉"
                    # Сброс прогресса
                    update_user_data(user_id, guessed_numbers='', attempts=0, total_attempts=0, hint_attempts_count=0)
                else:
                    # Сравниваем цифры
                    comparison = []
                    for i in range(7):
                        if int(guess[i]) > int(SECRET_CODE[i]):
                            comparison.append("↓")
                        elif int(guess[i]) < int(SECRET_CODE[i]):
                            comparison.append("↑")
                        else:
                            comparison.append("✓")
                    
                    hint_text = f"[id{user_id}|Пользователь], подсказка (↓ - меньше, ↑ - больше, ✓ - совпадает):\n"
                    hint_text += f"Ваш код: {guess}\n"
                    hint_text += f"Совпадения: {''.join(comparison)}"
                    
                    # Обновляем использование подсказки
                    update_user_data(
                        user_id, 
                        last_hint_use=datetime.datetime.now().isoformat(),
                        hint_attempts_count=1
                    )
                    
                    post_comment(hint_text)
            else:
                post_comment(f"[id{user_id}|Пользователь], используйте формат: !шанс XXXXXXX (7 цифр)")
        else:
            if total_attempts < 50:
                remaining = 50 - total_attempts
                response = f"[id{user_id}|Пользователь], подсказка станет доступна после 50 попыток. Вам осталось: {remaining}"
            else:
                response = f"[id{user_id}|Пользователь], вы уже использовали подсказку сегодня"
            
            post_comment(response)
        return
    
    # Проверяем, является ли сообщение кодом (7 цифр)
    if text.isdigit() and len(text) == 7:
        user_data = get_user_data(user_id)
        
        # Получаем доступные попытки
        daily_attempts = get_daily_attempts(user_id)
        
        if user_data:
            current_attempts = user_data[1]  # attempts
            total_attempts = user_data[2]  # total_attempts
            guessed = user_data[5] if user_data[5] else ""
            
            if current_attempts >= daily_attempts:
                post_comment(f"[id{user_id}|Пользователь], у вас закончились попытки на сегодня! Максимум: {daily_attempts}")
                return
            
            # Добавляем попытку
            new_attempts = current_attempts + 1
            new_total = total_attempts + 1
            
            # Сохраняем попытку
            if guessed:
                new_guessed = f"{guessed},{text}"
            else:
                new_guessed = text
            
            # Проверка кода
            if text == SECRET_CODE:
                response = f"[id{user_id}|Пользователь], 🎉 ПОЗДРАВЛЯЮ! Вы отгадали код от сейфа! 🎉"
                # Сброс прогресса
                update_user_data(
                    user_id, 
                    attempts=0, 
                    total_attempts=0, 
                    guessed_numbers='',
                    hint_attempts_count=0
                )
            else:
                remaining = daily_attempts - new_attempts
                
                response = f"[id{user_id}|Пользователь], ❌ Неверный код. Осталось попыток: {remaining}"
                
                # Подсказка о возможности использовать "шанс"
                if new_total >= 50 and (len(user_data) < 8 or user_data[7] == 0):
                    response += "\n💡 Вы можете использовать подсказку! Напишите в комментарии '!шанс XXXXXXX'"
                
                update_user_data(
                    user_id, 
                    attempts=new_attempts, 
                    total_attempts=new_total,
                    guessed_numbers=new_guessed
                )
        else:
            # Первая попытка
            update_user_data(
                user_id, 
                attempts=1, 
                total_attempts=1,
                guessed_numbers=text,
                is_subscriber=1 if check_subscription(user_id) else 0
            )
            response = f"[id{user_id}|Пользователь], ❌ Неверный код. Осталось попыток: {daily_attempts - 1}"
        
        post_comment(response)
        return
    
    # Если сообщение не подходит ни под одну команду, но это не пустое сообщение
    if text and not text.isspace():
        # Не отвечаем на случайные сообщения, чтобы не спамить
        pass

# Функция для проверки новых комментариев
def check_new_comments():
    last_comment_id = 0
    
    while True:
        try:
            # Получаем комментарии к посту
            comments = vk.wall.getComments(
                owner_id=f"-{GROUP_ID}",
                post_id=POST_ID,
                count=10,
                sort='asc'
            )
            
            if comments['items']:
                for comment in comments['items']:
                    if comment['id'] > last_comment_id:
                        # Пропускаем комментарии от группы
                        if comment['from_id'] > 0:  # Положительный ID - пользователь
                            user_id = comment['from_id']
                            text = comment['text']
                            process_comment(user_id, text)
                        
                        last_comment_id = comment['id']
            
            time.sleep(2)  # Проверяем каждые 2 секунды
            
        except Exception as e:
            print(f"Ошибка при проверке комментариев: {e}")
            time.sleep(10)

# Функция для обработки лайков (Callback API)
def handle_like(user_id):
    """Обработчик лайков (нужно настроить Callback API в сообществе)"""
    user_data = get_user_data(user_id)
    
    if user_data:
        # Добавляем бонус за лайк (если еще не получал)
        if not check_like_on_post(user_id):
            current_attempts = user_data[1]
            update_user_data(user_id, attempts=current_attempts + 5)
            
            post_comment(f"[id{user_id}|Пользователь], 👍 спасибо за лайк! Вы получили +5 попыток!")

# Запуск бота
if __name__ == "__main__":
    print("Бот запущен. Ожидание комментариев...")
    
    # Создаем пост с игрой (если нужно)
    # create_game_post()
    
    # Запускаем проверку комментариев
    try:
        check_new_comments()
    except KeyboardInterrupt:
        print("Бот остановлен")
