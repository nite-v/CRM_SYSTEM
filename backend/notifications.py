"""Фоновые уведомления о событиях задач (D05 M4).

При создании задачи или смене её статуса сервер отправляет «уведомление» —
запись в лог (консоль + файл notifications.log). Отправка идёт в рабочем
потоке через ThreadPoolExecutor, поэтому HTTP-ответ возвращается
мгновенно, а уведомление отрабатывает в фоне и НЕ блокирует основной поток.

Спека D05 M4: «Используйте threading или BackgroundScheduler, чтобы
пользователь получал ответ мгновенно, не дожидаясь работы уведомления».
"""
import atexit
import logging
import time
from concurrent.futures import Future, ThreadPoolExecutor

_executor = None
_logger = None


def _get_logger(app):
    """Лениво настраивает логгер уведомлений: консоль + файл (если задан)."""
    global _logger
    if _logger is not None:
        return _logger
    log = logging.getLogger('crm.notifications')
    log.setLevel(logging.INFO)
    log.propagate = False
    if not log.handlers:
        fmt = logging.Formatter('%(asctime)s  NOTIFY  %(message)s',
                                '%Y-%m-%d %H:%M:%S')
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        log.addHandler(sh)
        path = app.config.get('NOTIFICATIONS_LOG')
        if path:  # None в TestingConfig → только консоль, без файла
            try:
                fh = logging.FileHandler(path, encoding='utf-8')
                fh.setFormatter(fmt)
                log.addHandler(fh)
            except (OSError, PermissionError):
                pass  # нет прав на файл — работаем только в консоль
    _logger = log
    return log


def init_notifications(app):
    """Создаёт пул потоков и логгер. Вызывается из create_app()."""
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(max_workers=2,
                                       thread_name_prefix='notify')
    _get_logger(app)
    atexit.register(shutdown_notifications)


def shutdown_notifications():
    """Корректно останавливает пул потоков (atexit / teardown)."""
    global _executor
    if _executor is not None:
        _executor.shutdown(wait=False)
        _executor = None


def _format(event, task_id, title, actor_name, old_status, new_status):
    if event == 'task_created':
        return f'task_created       #{task_id} «{title}» — поставил {actor_name}'
    if event == 'task_status_changed':
        return (f'task_status_changed #{task_id} «{title}» — '
                f'{old_status} → {new_status} (инициатор: {actor_name})')
    return f'{event} #{task_id} «{title}»'


def _emit(logger, msg):
    # Имитация latency доставки уведомления (I/O: email/webhook), чтобы
    # асинхронность была видна в логах: строка NOTIFY появляется ПОСЛЕ
    # строки ответа сервера, а не до неё.
    time.sleep(0.3)
    logger.info(msg)


def notify(app, event, *, task_id, title, actor_name,
           old_status=None, new_status=None):
    """Планирует фоновую отправку уведомления; НЕ блокирует вызывающий поток.

    Возвращает concurrent.futures.Future — в тестах можно дождаться
    через ``future.result(timeout=...)``. В режиме TESTING пишется
    синхронно без потока и задержки, чтобы assert-ы были детерминированы.
    """
    logger = _get_logger(app)
    msg = _format(event, task_id, title, actor_name, old_status, new_status)
    if app.config.get('TESTING'):
        logger.info(msg)            # синхронно, без потока и задержки
        fut = Future()
        fut.set_result(None)
        return fut
    if _executor is None:
        init_notifications(app)
    return _executor.submit(_emit, logger, msg)
