"""JWT-утилиты (модуль D05 M3).

Access-токен — короткоживущий, передаётся в заголовке `Authorization: Bearer`
(API/JS) и хранится в httpOnly-cookie (для серверных страниц — навигация).
Refresh-токен — долгоживущий, только в httpOnly-cookie; обновляет access.

Сессии для аутентификации упразднены (см. спецификацию D05 M3).
"""
import datetime

import jwt
from flask import current_app, request


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _encode(token_type, subject, lifetime):
    now = _now()
    payload = {
        'sub': str(subject),
        'type': token_type,
        'iat': now,
        'exp': now + lifetime,
    }
    return jwt.encode(payload, current_app.config['SECRET_KEY'], algorithm='HS256')


def generate_access_token(user_id):
    return _encode('access', user_id, current_app.config['JWT_ACCESS_LIFETIME'])


def generate_refresh_token(user_id):
    return _encode('refresh', user_id, current_app.config['JWT_REFRESH_LIFETIME'])


def decode_token(token):
    """Проверяет подпись и срок действия. Бросает jwt.PyJWTError при ошибке."""
    return jwt.decode(token, current_app.config['SECRET_KEY'], algorithms=['HS256'])


def _extract_token():
    """Берёт токен из `Authorization: Bearer ...`, иначе из access-cookie."""
    auth = request.headers.get('Authorization', '')
    if auth.startswith('Bearer '):
        return auth[7:].strip()
    return request.cookies.get(current_app.config.get('JWT_COOKIE_NAME', 'access_token'))


def get_user_from_request():
    """Best-effort загрузка пользователя из JWT (для `before_request`).

    Возвращает User или None; не бросает исключений — используется
    на каждом запросе, включая публичные маршруты и статику.
    """
    token = _extract_token()
    if not token:
        return None
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        return None
    if payload.get('type') != 'access':
        return None
    try:
        user_id = int(payload.get('sub'))
    except (TypeError, ValueError):
        return None
    # Ленивый импорт — разрывает потенциальный цикл импорта с backend.__init__.
    from backend.repositories.user_repository import UserRepository
    return UserRepository.get_by_id(user_id)
