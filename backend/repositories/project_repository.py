"""Репозиторий проектов — доступ к таблице projects (D05 M3)."""
from backend.models import Project


class ProjectRepository:
    """Инкапсулирует доступ к данным проектов."""

    @classmethod
    def count(cls):
        return Project.query.count()
