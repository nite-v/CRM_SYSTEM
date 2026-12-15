"""Аутентификация: регистрация, вход, выход, профиль, refresh (модуль D05 M3).

Сессии упразднены. Вход выдаёт пару JWT:
  * access — короткоживущий, в заголовке `Authorization: Bearer` (API/JS)
            и в httpOnly-cookie (для серверных страниц — навигация браузера);
  * refresh — долгоживущий, только в httpOnly-cookie; обновляет access.

Прямые запросы к БД вынесены в `repositories/`.
"""
import jwt
from flask import (Blueprint, current_app, g, jsonify, redirect,
                   render_template, request, url_for)

from backend.decorators import login_required
from backend.models import Role
from backend.repositories import UserRepository
from backend.security import (decode_token, generate_access_token,
                              generate_refresh_token)
from backend.utils import wants_json

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')


# --------------------------------------------------------------------------- #
#  Вспомогательные функции                                                     #
# --------------------------------------------------------------------------- #
def _payload() -> dict:
    """Универсально читает JSON-тело или form-data."""
    data = request.get_json(silent=True)
    if isinstance(data, dict):
        return data
    return request.form.to_dict()


def _validate_registration(username: str, email: str, password: str) -> dict:
    """Возвращает dict ошибок (пусто — валидно). Запросы — через репозиторий."""
    errors = {}
    if len(username) < 3:
        errors['username'] = 'Логин должен быть не короче 3 символов'
    elif UserRepository.get_by_username(username):
        errors['username'] = 'Такой логин уже занят'

    if '@' not in email or '.' not in email.split('@', 1)[-1]:
        errors['email'] = 'Некорректный email'
    elif UserRepository.get_by_email(email):
        errors['email'] = 'Этот email уже используется'

    if len(password) < 6:
        errors['password'] = 'Пароль должен быть не короче 6 символов'
    return errors


def _access_lifetime_seconds() -> int:
    return int(current_app.config['JWT_ACCESS_LIFETIME'].total_seconds())


def _set_auth_cookies(resp, access_token, refresh_token):
    """Ставит access/refresh токены в httpOnly-cookie (для навигации по страницам)."""
    secure = current_app.config.get('JWT_COOKIE_SECURE', False)
    resp.set_cookie(current_app.config['JWT_COOKIE_NAME'], access_token,
                    httponly=True, samesite='Lax', secure=secure, path='/')
    resp.set_cookie(current_app.config['JWT_REFRESH_COOKIE_NAME'], refresh_token,
                    httponly=True, samesite='Lax', secure=secure, path='/')
    return resp


def _clear_auth_cookies(resp):
    resp.delete_cookie(current_app.config['JWT_COOKIE_NAME'], path='/')
    resp.delete_cookie(current_app.config['JWT_REFRESH_COOKIE_NAME'], path='/')
    return resp


# --------------------------------------------------------------------------- #
#  Регистрация                                                                 #
# --------------------------------------------------------------------------- #
@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """GET — HTML-форма; POST — создание пользователя (всегда WORKER)."""
    if request.method == 'GET':
        if g.user:
            return redirect(url_for('index'))
        return render_template('auth/register.html')

    data = _payload()
    username = (data.get('username') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''

    errors = _validate_registration(username, email, password)
    if errors:
        return jsonify({'error': 'Validation failed', 'errors': errors}), 400

    user = UserRepository.create(username=username, email=email,
                                 password=password, role=Role.WORKER)

    if wants_json():
        return jsonify({'message': 'Пользователь зарегистрирован',
                        'user': user.to_dict()}), 201
    return redirect(url_for('auth.login'))


# --------------------------------------------------------------------------- #
#  Вход / выход / обновление токена                                            #
# --------------------------------------------------------------------------- #
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """GET — HTML-форма; POST — проверка пароля и выдача JWT."""
    if request.method == 'GET':
        if g.user:
            return redirect(url_for('index'))
        return render_template('auth/login.html')

    data = _payload()
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''

    if not username or not password:
        return jsonify({'error': 'Поля username и password обязательны'}), 400

    user = UserRepository.get_by_username(username)
    if not user or not user.check_password(password):
        # Не раскрываем, что именно неверно (защита от user enumeration).
        return jsonify({'error': 'Неверный логин или пароль'}), 401

    access = generate_access_token(user.id)
    refresh = generate_refresh_token(user.id)
    next_url = request.args.get('next') or data.get('next') or '/'

    resp = jsonify({
        'message': 'Вы вошли в систему',
        'user': user.to_dict(),
        'access_token': access,
        'refresh_token': refresh,
        'token_type': 'Bearer',
        'expires_in': _access_lifetime_seconds(),
        'redirect': next_url,
    })
    _set_auth_cookies(resp, access, refresh)
    return resp, 200


@auth_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    """Очищает JWT-cookie. GET — удобно для кнопки в браузере."""
    if wants_json():
        resp = jsonify({'message': 'Вы вышли из системы'})
        _clear_auth_cookies(resp)
        return resp, 200
    resp = redirect(url_for('index'))
    _clear_auth_cookies(resp)
    return resp


@auth_bp.route('/refresh', methods=['POST'])
def refresh():
    """Обновляет access-токен по refresh-токену из httpOnly-cookie."""
    refresh_token = request.cookies.get(current_app.config['JWT_REFRESH_COOKIE_NAME'])
    if not refresh_token:
        return jsonify({'error': 'Отсутствует refresh-токен',
                        'code': 'unauthorized'}), 401
    try:
        payload = decode_token(refresh_token)
    except jwt.PyJWTError:
        return jsonify({'error': 'Невалидный или истёкший refresh-токен',
                        'code': 'unauthorized'}), 401
    if payload.get('type') != 'refresh':
        return jsonify({'error': 'Неверный тип токена',
                        'code': 'unauthorized'}), 401
    try:
        user_id = int(payload.get('sub'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Невалидный refresh-токен',
                        'code': 'unauthorized'}), 401
    user = UserRepository.get_by_id(user_id)
    if user is None:
        return jsonify({'error': 'Пользователь не найден',
                        'code': 'unauthorized'}), 401

    access = generate_access_token(user.id)
    resp = jsonify({
        'access_token': access,
        'token_type': 'Bearer',
        'expires_in': _access_lifetime_seconds(),
    })
    secure = current_app.config.get('JWT_COOKIE_SECURE', False)
    resp.set_cookie(current_app.config['JWT_COOKIE_NAME'], access,
                    httponly=True, samesite='Lax', secure=secure, path='/')
    return resp, 200


# --------------------------------------------------------------------------- #
#  Текущий пользователь                                                        #
# --------------------------------------------------------------------------- #
@auth_bp.route('/me', methods=['GET'])
@login_required
def me():
    """Профиль текущего пользователя. Защищён @login_required."""
    return jsonify({'user': g.user.to_dict()}), 200
