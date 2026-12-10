"""
Точка входа в приложение CRM-системы.

Запуск:
    python run.py
Сервер поднимается на http://127.0.0.1:5000
"""
from backend import create_app

app = create_app('development')

if __name__ == '__main__':
    # debug=True — автоперезагрузка при изменениях кода и подробные ошибки.
    # На production отключается (см. backend/config.py -> ProductionConfig).
    app.run(host='127.0.0.1', port=5000, debug=True)
