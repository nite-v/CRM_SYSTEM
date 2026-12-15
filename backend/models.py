"""
Модели базы данных CRM-системы (модуль D02).

Сущности: User, Project, Task, Comment.

Связи:
  - User 1—N Project   (created_by): менеджер создаёт проекты
  - User 1—N Task      (created_by): менеджер ставит задачи
  - User 1—N Task      (assigned_to): исполнителю назначены задачи
  - Project 1—N Task   (project_id): проект содержит задачи
  - Task 1—N Comment   (task_id): у задачи есть комментарии
  - User 1—N Comment   (author_id): пользователь пишет комментарии
  - Project M—N User   (members): участники проекта через ассоциативную
                                 таблицу project_members
"""
import enum
from datetime import datetime, timezone

from werkzeug.security import generate_password_hash, check_password_hash

from backend import db


# --------------------------------------------------------------------------- #
#  Перечисления (enum)                                                         #
# --------------------------------------------------------------------------- #
class Role(enum.Enum):
    """Роли пользователей системы (RBAC)."""
    ADMIN = "admin"
    MANAGER = "manager"
    WORKER = "worker"


class TaskStatus(enum.Enum):
    """Статусы задачи для Канбан-доски: Todo → In Progress → Done."""
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class TaskPriority(enum.Enum):
    """Приоритет задачи (для аналитики и сортировки)."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# --------------------------------------------------------------------------- #
#  Ассоциативная таблица для связи M:N Project ↔ User (участники проекта)      #
# --------------------------------------------------------------------------- #
project_members = db.Table(
    "project_members",
    db.Column("project_id", db.Integer, db.ForeignKey("projects.id"), primary_key=True),
    db.Column("user_id", db.Integer, db.ForeignKey("users.id"), primary_key=True),
)


# --------------------------------------------------------------------------- #
#  Модели                                                                      #
# --------------------------------------------------------------------------- #
class User(db.Model):
    """Пользователь системы — Admin / Manager / Worker."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(128), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.Enum(Role), nullable=False, default=Role.WORKER)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # --- Связи -------------------------------------------------------------
    # foreign_keys строкой — классы Project/Task/Comment определяются ниже.
    projects_created = db.relationship(
        "Project", back_populates="creator", foreign_keys="Project.created_by"
    )
    tasks_created = db.relationship(
        "Task", back_populates="creator", foreign_keys="Task.created_by"
    )
    tasks_assigned = db.relationship(
        "Task", back_populates="assignee", foreign_keys="Task.assigned_to"
    )
    comments = db.relationship(
        "Comment", back_populates="author", foreign_keys="Comment.author_id"
    )
    # M:N — проекты, в которых пользователь является участником
    projects_member = db.relationship(
        "Project", secondary=project_members, back_populates="members"
    )

    # --- Пароли ------------------------------------------------------------
    def set_password(self, password: str) -> None:
        """Хэширует пароль (werkzeug) и сохраняет в password_hash."""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Проверяет пароль против сохранённого хэша."""
        return check_password_hash(self.password_hash, password)

    # --- Сериализация (D03) -----------------------------------------------
    def to_dict(self, include_email: bool = True) -> dict:
        """Безопасное представление пользователя для JSON-ответов.

        Хэш пароля НИКОГДА не попадает в ответ.
        """
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email if include_email else None,
            'role': self.role.value,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self):
        return f"<User {self.username} ({self.role.value})>"


class Project(db.Model):
    """Проект — контейнер задач, создаётся менеджером."""

    __tablename__ = "projects"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    description = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # --- Связи -------------------------------------------------------------
    creator = db.relationship("User", back_populates="projects_created", foreign_keys=[created_by])
    tasks = db.relationship("Task", back_populates="project", cascade="all, delete-orphan")
    members = db.relationship("User", secondary=project_members, back_populates="projects_member")

    def __repr__(self):
        return f"<Project {self.name}>"


class Task(db.Model):
    """Задача в проекте, назначенная исполнителю."""

    __tablename__ = "tasks"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.Enum(TaskStatus), nullable=False, default=TaskStatus.TODO)
    priority = db.Column(db.Enum(TaskPriority), nullable=False, default=TaskPriority.MEDIUM)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=False)
    assigned_to = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    deadline = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # --- Связи -------------------------------------------------------------
    project = db.relationship("Project", back_populates="tasks", foreign_keys=[project_id])
    assignee = db.relationship("User", back_populates="tasks_assigned", foreign_keys=[assigned_to])
    creator = db.relationship("User", back_populates="tasks_created", foreign_keys=[created_by])
    comments = db.relationship("Comment", back_populates="task", cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        """Сериализация задачи для JSON-API (Канбан-доска, ИИ-анализ).

        Хэши и внутренние поля не попадают в ответ.
        """
        return {
            'id': self.id,
            'title': self.title,
            'description': self.description,
            'status': self.status.value,
            'priority': self.priority.value,
            'project_id': self.project_id,
            'project_name': self.project.name if self.project else None,
            'assigned_to': self.assigned_to,
            'assignee': self.assignee.username if self.assignee else None,
            'created_by': self.created_by,
            'creator': self.creator.username if self.creator else None,
            'deadline': self.deadline.isoformat() if self.deadline else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self):
        return f"<Task {self.title} [{self.status.value}]>"


class Comment(db.Model):
    """Комментарий к задаче."""

    __tablename__ = "comments"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    # --- Связи -------------------------------------------------------------
    task = db.relationship("Task", back_populates="comments", foreign_keys=[task_id])
    author = db.relationship("User", back_populates="comments", foreign_keys=[author_id])

    def __repr__(self):
        return f"<Comment by user#{self.author_id} on task#{self.task_id}>"
