"""ИИ-ассистент: эндпоинт анализа приоритетов (D05 M4).

POST /api/ai/advice  — собирает задачи пользователя в статусе «в работе»
                       и возвращает рекомендацию LLM (или офлайн-stub).
GET  /api/ai/status  — отладочный: показывает цепочку провайдеров и какие
                       ключи заданы (без самих ключей). Помогает понять,
                       почему ИИ «не работает».
Аутентификация — JWT.
"""
from flask import Blueprint, current_app, g, jsonify

from backend.ai_assistant import generate_advice, get_providers
from backend.decorators import login_required
from backend.models import TaskStatus
from backend.repositories import TaskRepository

ai_bp = Blueprint('ai', __name__, url_prefix='/api/ai')


def _in_progress_for(user):
    """Задачи «в работе», видимые пользователю по роли.

    Worker — назначенные ему; Manager — созданные им (если нет назначенных);
    Admin — все в работе (если нет назначенных).
    """
    tasks = TaskRepository.list_in_progress_assigned_to(user.id)
    if tasks:
        return tasks
    if user.role.value == 'manager':
        return [t for t in TaskRepository.list_created_by(user.id)
                if t.status == TaskStatus.IN_PROGRESS]
    if user.role.value == 'admin':
        return [t for t in TaskRepository.list_all()
                if t.status == TaskStatus.IN_PROGRESS]
    return []


@ai_bp.route('/status', methods=['GET'])
@login_required
def status():
    """Отладочный эндпоинт: цепочка провайдеров и наличие ключей.

    Возвращает список провайдеров, которые будут пробоваться при вызове
    /api/ai/advice, и какие API-ключи заданы (true/false, без значений).
    Удобно для диагностики «почему ИИ не работает».
    """
    app = current_app._get_current_object()
    chain = get_providers(app)
    return jsonify({
        'llm_provider': app.config.get('LLM_PROVIDER', 'auto'),
        'chain': [p.name for p in chain],
        'keys': {
            'deepseek': bool(app.config.get('DEEPSEEK_API_KEY')),
            'openrouter': bool(app.config.get('OPENROUTER_API_KEY')),
        },
        'models': {
            'deepseek': app.config.get('DEEPSEEK_MODEL', 'deepseek-chat'),
            'openrouter': app.config.get(
                'OPENROUTER_MODEL', 'z-ai/glm-5.3:free'),
        },
        'hint': ('Если chain только [llmf, stub] — задайте DEEPSEEK_API_KEY '
                 'или OPENROUTER_API_KEY в .env и перезапустите сервер. '
                 'Если chain = [stub] — LLM_PROVIDER=stub.'),
    }), 200


@ai_bp.route('/advice', methods=['POST'])
@login_required
def advice():
    """Совет от ИИ по задачам пользователя в статусе «в работе»."""
    user = g.user
    tasks = _in_progress_for(user)
    if not tasks:
        return jsonify({
            'advice': ('У вас нет задач в статусе «в работе». '
                       'Отличный момент взять новую из колонки Todo!'),
            'tasks_analyzed': 0,
            'provider': 'none',
            'model': None,
        }), 200

    advice, provider, model = generate_advice(
        current_app._get_current_object(), user, tasks)
    return jsonify({
        'advice': advice,
        'tasks_analyzed': len(tasks),
        'provider': provider,
        'model': model,
        'tasks': [t.to_dict() for t in tasks],
    }), 200
