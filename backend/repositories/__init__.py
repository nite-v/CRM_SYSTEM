"""Слой доступа к данным — Repository Pattern (модуль D05 M3).

Контроллеры (auth.py, admin.py, tasks.py) обращаются к репозиториям,
а не к моделям и SQLAlchemy напрямую. Это разделяет ответственность:
контроллер — HTTP/представление, репозиторий — запросы к БД.
"""
from .user_repository import UserRepository
from .task_repository import TaskRepository
from .project_repository import ProjectRepository
from .comment_repository import CommentRepository

__all__ = [
    'UserRepository',
    'TaskRepository',
    'ProjectRepository',
    'CommentRepository',
]
