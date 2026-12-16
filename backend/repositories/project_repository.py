"""Репозиторий проектов — доступ к таблице projects (D05 M3 → M4)."""
from backend import db
from backend.models import Project


class ProjectRepository:
    """Инкапсулирует доступ к данным проектов."""

    @classmethod
    def get_by_id(cls, project_id):
        return db.session.get(Project, project_id)

    @classmethod
    def list_all(cls):
        return Project.query.order_by(Project.id).all()

    @classmethod
    def list_created_by(cls, user_id):
        """Проекты, созданные пользователем (для manager)."""
        return Project.query.filter_by(created_by=user_id) \
            .order_by(Project.id).all()

    @classmethod
    def count(cls):
        return Project.query.count()
