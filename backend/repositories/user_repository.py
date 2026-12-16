"""Репозиторий пользователей — доступ к таблице users (D05 M3).

Все запросы к User инкапсулированы здесь; контроллеры вызывают только
эти методы. Хэширование пароля — доменная логика модели (User.set_password),
а не запрос, поэтому осталось в модели.
"""
from backend import db
from backend.models import Role, User


class UserRepository:
    """Инкапсулирует доступ к данным пользователей."""

    @classmethod
    def get_by_id(cls, user_id):
        return db.session.get(User, user_id)

    @classmethod
    def get_by_username(cls, username):
        return User.query.filter_by(username=username).first()

    @classmethod
    def get_by_email(cls, email):
        return User.query.filter_by(email=email).first()

    @classmethod
    def list_all(cls):
        """Все пользователи, отсортированные по id (стабильный порядок)."""
        return User.query.order_by(User.id).all()

    @classmethod
    def list_workers(cls):
        """Все исполнители (role=WORKER) — для формы создания задачи (M4)."""
        return User.query.filter_by(role=Role.WORKER).order_by(User.id).all()

    @classmethod
    def count(cls):
        return User.query.count()

    @classmethod
    def create(cls, *, username, email, password, role=Role.WORKER):
        user = User(username=username, email=email, role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user

    @classmethod
    def update_role(cls, user, role):
        user.role = role
        db.session.commit()
        return user

    @classmethod
    def delete(cls, user):
        db.session.delete(user)
        db.session.commit()
