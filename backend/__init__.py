"""
Пакет backend — ядро приложения.

Содержит фабрику приложения (create_app) и общие расширения.
Код строго разделён: БД (models.py), аутентификация (auth.py),
RBAC-декораторы (decorators.py), админские маршруты (admin.py).
"""
from flask import Flask, g, render_template, session
from flask_sqlalchemy import SQLAlchemy

# Общий экземпляр SQLAlchemy. Инициализируется в create_app().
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

    # В режиме разработки автоматически создаём таблицы, если их ещё нет.
    if app.config.get('DEBUG'):
        from backend import models  # noqa: F401  — регистрирует модели
        with app.app_context():
            db.create_all()

    # --- Загрузка текущего пользователя из сессии (D03) -------------------
    # `g.user` доступен во всех декораторах и маршрутах.
    @app.before_request
    def load_current_user():
        from backend.models import User
        user_id = session.get('user_id')
        g.user = db.session.get(User, user_id) if user_id else None

    # --- Blueprints -------------------------------------------------------
    from backend.admin import admin_bp
    from backend.auth import auth_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)

    # --- Приветственная страница -----------------------------------------
    @app.route('/')
    def index():
        return render_template('index.html')

    return app