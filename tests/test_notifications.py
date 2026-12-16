"""Тесты фоновых уведомлений (D05 M4).

Проверяют форматирование сообщений и что ``notify`` пишет уведомление в лог.
В TestingConfig notify работает синхронно (без потока/задержки) —
детерминированно. Асинхронность (ThreadPoolExecutor + задержка) проверяется
ручным прогоном на development-конфиге (см. отчёт M4).
"""
import logging

from backend.notifications import _format, _get_logger, notify


class _Cap(logging.Handler):
    """Перехватывает сообщения логгера crm.notifications в список."""

    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record.getMessage())


def test_format_created():
    msg = _format('task_created', 5, 'Deploy на прод', 'alice', None, None)
    assert 'task_created' in msg
    assert '#5' in msg
    assert 'Deploy на прод' in msg
    assert 'alice' in msg


def test_format_status_changed():
    msg = _format('task_status_changed', 5, 'Deploy', 'alice',
                  'todo', 'in_progress')
    assert 'task_status_changed' in msg
    assert 'todo' in msg and 'in_progress' in msg
    assert 'alice' in msg


def test_notify_returns_future_and_logs(app):
    logger = _get_logger(app)
    cap = _Cap()
    logger.addHandler(cap)
    try:
        fut = notify(app, 'task_created',
                     task_id=42, title='Починить форму', actor_name='manager')
        fut.result(timeout=3)
    finally:
        logger.removeHandler(cap)
    assert any('task_created' in m and 'Починить форму' in m
               for m in cap.records)


def test_notify_status_changed_logs(app):
    logger = _get_logger(app)
    cap = _Cap()
    logger.addHandler(cap)
    try:
        notify(app, 'task_status_changed', task_id=7, title='Bug',
               actor_name='worker', old_status='todo',
               new_status='in_progress')
    finally:
        logger.removeHandler(cap)
    assert any('todo' in m and 'in_progress' in m for m in cap.records)
