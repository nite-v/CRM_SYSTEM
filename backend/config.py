"""Конфигурация приложения для разных сред выполнения."""
import os
from datetime import timedelta

# Загружаем .env из корня проекта ДО чтения конфига, чтобы переменные
# окружения (DEEPSEEK_API_KEY, OPENROUTER_API_KEY и др.) были видны
# в os.environ.get() ниже. python-dotenv обязателен (см. requirements.txt).
try:
    from dotenv import load_dotenv
    _BASE = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
    load_dotenv(os.path.join(_BASE, '.env'))
except ImportError:
    # python-dotenv не установлен — переменные берутся из системного окружения.
    pass

BASE_DIR = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))


class Config:
    """Базовая конфигурация, общая для всех сред."""

    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # --- JWT (D05 M3): сессии упразднены, аутентификация по токенам --------
    JWT_ACCESS_LIFETIME = timedelta(hours=2)
    JWT_REFRESH_LIFETIME = timedelta(days=14)
    JWT_COOKIE_NAME = 'access_token'
    JWT_REFRESH_COOKIE_NAME = 'refresh_token'
    JWT_COOKIE_SECURE = False  # в production — True (только HTTPS)

    # --- ИИ-ассистент (D05 M4): мультипровайдерная цепочка ------------------
    # LLM_PROVIDER:
    #   'auto' (по умолчанию) — цепочка DeepSeek → OpenRouter → llmf → stub.
    #     Провайдеры без API-ключа пропускаются; stub замыкает цепочку.
    #   'deepseek' / 'openrouter' / 'llmf' — только указанный + stub.
    #   'stub' — только офлайн-эвристика (тесты, мгновенный ответ без сети).
    LLM_PROVIDER = os.environ.get('LLM_PROVIDER', 'auto')
    LLM_TEMPERATURE = 0.3
    LLM_MAX_TOKENS = 512

    # DeepSeek — работает в РФ без VPN, надёжный, ~$0.27/1M токенов.
    # Ключ: https://platform.deepseek.com/api_keys
    DEEPSEEK_API_KEY = os.environ.get('DEEPSEEK_API_KEY')
    DEEPSEEK_MODEL = os.environ.get('DEEPSEEK_MODEL', 'deepseek-chat')
    DEEPSEEK_TIMEOUT = 25

    # OpenRouter — агрегатор моделей, работает в РФ, есть free-модели.
    # Ключ: https://openrouter.ai/keys (бесплатный, free-модели $0)
    OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY')
    OPENROUTER_MODEL = os.environ.get(
        'OPENROUTER_MODEL', 'z-ai/glm-5.3:free')  # GLM, бесплатно
    OPENROUTER_TIMEOUT = 25

    # llmf (LLMFree) — keyless, без регистрации. Ненадёжный в РФ, оставлен
    # как «последняя попытка без ключа» перед stub.
    # Таймауты уменьшены (5/12 c) — чтобы при падении llmf фолбэк на stub
    # срабатывал быстрее, и модалка не «висела» 20 секунд.
    LLMF_MODEL = os.environ.get('LLMF_MODEL', 'best')
    LLMF_TIMEOUT = 5               # секунд на один HTTP-запрос к провайдеру
    LLMF_DEADLINE = 12             # жёсткий кап на вызов (UI не висит)
    LLMF_MAX_ATTEMPTS = 3          # сколько провайдеров перебирать до фолбэка

    NOTIFICATIONS_LOG = 'notifications.log'  # фоновые уведомления (M4)


class DevelopmentConfig(Config):
    """Локальная разработка: отладка включена, SQLite-файл в instance/."""

    DEBUG = True
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        'DATABASE_URL',
        'sqlite:///' + os.path.join(BASE_DIR, 'instance', 'crm.db')
    )


class ProductionConfig(Config):
    """Production: отладка выключена, строка подключения из окружения."""

    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL')
    JWT_COOKIE_SECURE = True  # cookie передаются только по HTTPS


class TestingConfig(Config):
    """Тесты: in-memory SQLite, TESTING=True, ИИ-stub (без сети)."""

    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    LLM_PROVIDER = 'stub'        # тесты идут офлайн, без вызова LLM
    NOTIFICATIONS_LOG = None     # без файла — только консоль


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig,
}
