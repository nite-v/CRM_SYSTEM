"""Общие хелперы для маршрутов и декораторов (модуль D03)."""
from flask import request


def wants_json() -> bool:
    """True, если клиент ожидает JSON, а не HTML-страницу.

    Считаем JSON-ориентированными все маршруты `/api/` и `/admin/`
    (это REST-подобные endpoints), а также запросы с заголовком
    `Content-Type: application/json` или с приоритетом `application/json`
    в Accept.
    """
    if request.path.startswith(('/api/', '/admin/')):
        return True
    if request.is_json:
        return True
    accept = request.accept_mimetypes
    return accept['application/json'] >= accept['text/html']