"""Репозиторий задач — доступ к таблице tasks (D05 M3)."""
from backend import db
from backend.models import Task, TaskStatus


class TaskRepository:
    """Инкапсулирует доступ к данным задач."""

    @classmethod
    def get_by_id(cls, task_id):
        return db.session.get(Task, task_id)

    @classmethod
    def create(cls, *, title, description, status, priority, project_id,
               assigned_to, created_by, deadline=None):
        """Создаёт задачу и коммитит. ``status``/``priority`` — значения enum."""
        task = Task(title=title, description=description, status=status,
                    priority=priority, project_id=project_id,
                    assigned_to=assigned_to, created_by=created_by,
                    deadline=deadline)
        db.session.add(task)
        db.session.commit()
        return task

    @classmethod
    def list_all(cls):
        return Task.query.order_by(Task.created_at.desc()).all()

    @classmethod
    def count(cls):
        return Task.query.count()

    @classmethod
    def list_created_by(cls, user_id):
        """Задачи, созданные пользователем (для manager)."""
        return Task.query.filter_by(created_by=user_id) \
            .order_by(Task.created_at.desc()).all()

    @classmethod
    def list_assigned_to(cls, user_id):
        """Задачи, назначенные пользователю (для worker)."""
        return Task.query.filter_by(assigned_to=user_id) \
            .order_by(Task.created_at.desc()).all()

    @classmethod
    def list_in_progress_assigned_to(cls, user_id):
        """Задачи «в работе» у исполнителя — для ИИ-анализа приоритетов (M4)."""
        return Task.query.filter_by(
            assigned_to=user_id, status=TaskStatus.IN_PROGRESS
        ).all()

    @classmethod
    def update_status(cls, task, status):
        task.status = status
        db.session.commit()
        return task
