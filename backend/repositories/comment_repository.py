"""Репозиторий комментариев — доступ к таблице comments (D05 M3)."""
from backend.models import Comment


class CommentRepository:
    """Инкапсулирует доступ к данным комментариев."""

    @classmethod
    def count(cls):
        return Comment.query.count()
