import vk_api
import random
import re
import json
import os
from database import GameDB
from config import TOKEN, GROUP_ID, POST_ID, SECRET_CODE, CONFIRMATION_TOKEN, ADMIN_ID
from flask import Flask, request, jsonify

app = Flask(__name__)

# Инициализация VK
vk_session = vk_api.VkApi(token=TOKEN)
vk = vk_session.get_api()
db = GameDB()


def send_message(user_id, message):
    """Отправка сообщения пользователю"""
    try:
        vk.messages.send(
            user_id=user_id,
            message=message,
            random_id=random.randint(1, 2 ** 31)
        )
    except Exception as e:
        print(f"Ошибка отправки сообщения: {e}")


def reply_to_comment(comment_id, user_id, message):
    """Ответ на комментарий"""
    try:
        vk.wall.createComment(
            owner_id='-' + GROUP_ID,
            post_id=POST_ID,
            from_group=1,
            reply_to_comment=comment_id,
            message=message[:1000]  # Обрезаем если слишком длинное
        )
    except Exception as e:
        print(f"Ошибка ответа на комментарий: {e}")


def check_subscriber(user_id):
    """Проверка подписки"""
    try:
        members = vk.groups.isMember(group_id=GROUP_ID, user_id=user_id)
        return bool(members)
    except:
        return False


def check_like(user_id):
    """Проверка лайка"""
    try:
        likes = vk.likes.isLiked(
            user_id=user_id,
            type='post',
            owner_id='-' + GROUP_ID,
            item_id=POST_ID
        )
        return bool(likes['liked'])
    except:
        return False


def check_repost(user_id):
    """Проверка репоста"""
    try:
        reposts = vk.wall.getReposts(
            owner_id='-' + GROUP_ID,
            post_id=POST_ID,
            count=1000
        )
        for item in reposts['items']:
            if item['from_id'] == user_id:
                return True
        return False
    except:
        return False


def calculate_attempts(user_id):
    """Расчет доступных попыток"""
    user = db.get_user(user_id)
    base_attempts = 3  # базовые попытки

    is_sub = check_subscriber(user_id)
    if is_sub:
        base_attempts += 7
        db.update_subscriber(user_id, 1)

    if check_like(user_id):
        base_attempts += 5
        db.update_check(user_id, 'like')

    if check_repost(user_id):
        base_attempts += 15
        db.update_check(user_id, 'repost')

    return base_attempts


def handle_comment(text, user_id, comment_id):
    """Обработка комментария"""
    text = text.lower().strip()
    user = db.get_user(user_id)
    max_attempts = calculate_attempts(user_id)

    # Проверка остатка попыток
    if text == 'попытки':
        attempts_left = max_attempts - user['attempts_today']
        guessed = user['guessed_numbers'].strip(',')
        if guessed:
            msg = f"Осталось попыток: {attempts_left}\nПробовали: {guessed}"
        else:
            msg = f"Осталось попыток: {attempts_left}\nВы еще не пробовали угадать код"

        reply_to_comment(comment_id, user_id, msg)
        return

    # Подсказка шанс
    if text.startswith('шанс') and user['total_attempts'] >= 50 * (user['hints_used'] + 1):
        match = re.search(r'шанс\s+(\d+)', text)
        if match:
            guess = match.group(1)
            if len(guess) == 7 and guess.isdigit():
                if int(guess) > int(SECRET_CODE):
                    hint = "🔻 Загаданный код МЕНЬШЕ"
                elif int(guess) < int(SECRET_CODE):
                    hint = "🔺 Загаданный код БОЛЬШЕ"
                else:
                    hint = "🎯 Это и есть код! Напиши его как отгадку"

                db.add_hint(user_id)
                reply_to_comment(comment_id, user_id, hint)
            else:
                reply_to_comment(comment_id, user_id,
                                 "❌ Нужно написать 7 цифр после слова шанс. Например: шанс 1234567")
        return

    # Попытка угадать код
    if len(text) == 7 and text.isdigit():
        if user['attempts_today'] >= max_attempts:
            reply_to_comment(comment_id, user_id,
                             "❌ У тебя закончились попытки на сегодня!\n"
                             "Завтра будут новые. А пока можешь:\n"
                             "👍 Поставить лайк (+5 попыток)\n"
                             "📢 Сделать репост (+15 попыток)\n"
                             "👥 Подписаться (+7 попыток)")
            return

        db.add_attempt(user_id, text)

        if text == SECRET_CODE:
            reply_to_comment(comment_id, user_id,
                             "🎉🎉🎉 ПОБЕДА! Ты отгадал код от сейфа!\n"
                             "Напиши в сообщения группы для получения приза!")

            # Отправляем уведомление админу в ЛС
            try:
                vk.messages.send(
                    user_id=ADMIN_ID,
                    message=f"Пользователь vk.com/id{user_id} отгадал код!",
                    random_id=random.randint(1, 2 ** 31)
                )
            except:
                pass
        else:
            attempts_left = max_attempts - user['attempts_today']
            reply_to_comment(comment_id, user_id,
                             f"❌ Неверный код. Осталось попыток: {attempts_left}")


@app.route('/api/webhooks/', methods=['POST'])
def webhook():
    data = request.get_json()

    # Проверка подтверждения сервера
    if data.get('type') == 'confirmation':
        return CONFIRMATION_TOKEN

    # Обработка новых комментариев
    if data.get('type') == 'wall_reply_new':
        comment = data['object']

        # Проверяем что комментарий под нужным постом
        if comment['post_id'] == int(POST_ID) and comment['owner_id'] == -int(GROUP_ID):
            # Игнорируем свои комментарии
            if comment['from_id'] > 0 and comment.get('from_group', 0) == 0:
                user_id = comment['from_id']
                comment_id = comment['id']
                text = comment['text']

                # Обрабатываем комментарий
                handle_comment(text, user_id, comment_id)

    return 'ok'


if __name__ == '__main__':
    # Для BotHost нужно использовать переменные окружения
    port = int(os.environ.get('PORT', 5000))

    app.run(host='0.0.0.0', port=port)
