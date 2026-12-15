"""Конфигурация приложения для разных сред выполнения."""
import os
from datetime import timedelta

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
    """Тесты: in-memory SQLite, TESTING=True."""

    TESTING = True
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig,
    'default': DevelopmentConfig,
}