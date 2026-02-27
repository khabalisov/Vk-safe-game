from flask import Flask, request
import os

app = Flask(__name__)

# ВСТАВЬ СВОЙ КОД ПОДТВЕРЖДЕНИЯ ИЗ CONFIG.PY
CONFIRMATION_TOKEN = '5f7a3b9c'  # замени на свой код из config.py

@app.route('/api/webhooks/', methods=['POST'])
def webhook():
    print("🔥 Получен запрос!")
    data = request.get_json()
    print(f"📦 Данные: {data}")
    
    # Проверка подтверждения сервера
    if data.get('type') == 'confirmation':
        print("✅ Отправляем код подтверждения")
        return CONFIRMATION_TOKEN
    
    print("👋 Отправляем OK")
    return 'ok'

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)

