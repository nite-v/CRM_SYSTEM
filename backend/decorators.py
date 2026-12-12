"""Декораторы аутентификации и RBAC (модуль D03).

Все декораторы работают в контексте запроса и используют
`g.user`, установленный в `create_app()` через `before_request`.
Если пользователь не аутентифицирован — `g.user is None`.
"""
from functools import wraps

from flask import g, jsonify, redirect, request, url_for

from backend.utils import wants_json


def _unauthorized():
    """JSON 401 для API-клиентов или редирект на страницу входа для браузера."""
    if wants_json():
        return jsonify({'error': 'Authentication required', 'code': 'unauthorized'}), 401
    return redirect(url_for('auth.login', next=request.path))


def login_required(view):
    """Требует, чтобы пользователь был аутентифицирован (сессия с user_id)."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if getattr(g, 'user', None) is None:
            return _unauthorized()
        return view(*args, **kwargs)

    return wrapper


def role_required(*roles):
    """Требует, чтобы у текущего пользователя была одна из указанных ролей.

    Args:
        *roles: набор ролей, например `role_required('admin', 'manager')`.
                Принимает как `Role` (enum), так и строковые значения.
    """
    allowed = {r.value if hasattr(r, 'value') else str(r) for r in roles}

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = getattr(g, 'user', None)
            if user is None:
                return _unauthorized()
            if user.role.value not in allowed:
                return jsonify({
                    'error': 'Forbidden',
                    'code': 'forbidden',
                    'required_roles': sorted(allowed),
                    'your_role': user.role.value,
                }), 403
            return view(*args, **kwargs)

        return wrapper

    return decorator


def admin_required(view):
    """Только ADMIN."""
    return role_required('admin')(view)


def manager_required(view):
    """MANAGER или ADMIN."""
    return role_required('manager', 'admin')(view)