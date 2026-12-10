"""
Пакет backend — ядро приложения.

Содержит фабрику приложения (create_app) и общие расширения.
Код строго разделён: БД (models.py), API и маршруты (будут добавлены в D02+),
интерфейс — в templates/ и static/.
"""
from flask import Flask, render_template
from flask_sqlalchemy import SQLAlchemy

# Общий экземпляр SQLAlchemy. Инициализируется в create_app(),
# импортируется backend.models в модуле D02 при описании моделей.
db = SQLAlchemy()


def create_app(config_name: str = 'development') -> Flask:
    """Фабрика приложения: создаёт и настраивает Flask-приложение.

    Args:
        config_name: имя конфигурации ('development' | 'production' | 'testing').
    """
    app = Flask(__name__,
                template_folder='../templates',
                static_folder='../static')

    # Загрузка конфигурации
    from backend.config import config
    app.config.from_object(config.get(config_name, config['default']))

    # Инициализация расширений
    db.init_app(app)

    # --- Маршруты -------------------------------------------------------
    # Приветственная страница. Регистрация blueprints (auth, api, tasks ...)
    # будет добавлена в последующих модулях D02+.
    @app.route('/')
    def index():
        return render_template('index.html')

    return app
