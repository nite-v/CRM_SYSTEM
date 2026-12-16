"""
Пакет backend — ядро приложения.

Содержит фабрику приложения (create_app) и общие расширения.
Код строго разделён: БД (models.py), аутентификация (auth.py),
RBAC-декораторы (decorators.py), админские маршруты (admin.py).
"""
from flask import Flask, g, redirect, render_template, request, url_for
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

    # --- Загрузка текущего пользователя из JWT (D05 M3) -------------------
    # `g.user` доступен во всех декораторах и маршрутах. Сессии упразднены:
    # токен берётся из заголовка `Authorization: Bearer` (API/JS) либо из
    # httpOnly-cookie `access_token` (навигация по серверным страницам).
    @app.before_request
    def load_current_user():
        from backend.security import get_user_from_request
        g.user = get_user_from_request()

    # --- Blueprints -------------------------------------------------------
    from backend.admin import admin_bp
    from backend.ai import ai_bp
    from backend.auth import auth_bp
    from backend.tasks import tasks_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(ai_bp)

    # --- Фоновые уведомления (D05 M4) -------------------------------------
    # Пул потоков + логгер; корректный shutdown регистрируется через atexit.
    from backend.notifications import init_notifications
    init_notifications(app)

    # --- Приветственная страница -----------------------------------------
    @app.route('/')
    def index():
        return render_template('index.html')

    # --- HTML-страницы интерфейса (модуль D05 M1) ------------------------
    from backend.decorators import login_required
    from backend.models import Role

    @app.route('/dashboard')
    @login_required
    def dashboard():
        """Канбан-доска текущего пользователя."""
        return render_template('dashboard.html')

    @app.route('/admin/panel')
    def admin_panel():
        """Панель администратора (HTML-страница).

        Маршрут находится под /admin/, но это страница, а не API-эндпоинт.
        Поэтому доступ проверяем вручную и редиректим в браузер, а не через
        @login_required: декоратор для путей /admin/* отдаёт JSON 401
        (см. utils.wants_json), что для страницы — плохой UX. А API-эндпоинты
        /admin/users, /admin/stats остаются под @admin_required (JSON 403).
        """
        if g.user is None:
            return redirect(url_for('auth.login', next=request.path))
        if g.user.role != Role.ADMIN:
            return redirect(url_for('dashboard'))
        return render_template('admin/panel.html')

    return app