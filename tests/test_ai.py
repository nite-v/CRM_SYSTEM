"""Тесты ИИ-ассистента (D05 M4).

TestingConfig.LLM_PROVIDER='stub' — тесты идут офлайн, без вызова LLM.
Проверяют: построение промпта, эвристику stub, фабрику провайдеров
(цепочка в 'auto', одиночный режим, DeepSeek/OpenRouter только при ключе),
fallback на stub при сбое и эндпоинт POST /api/ai/advice.
"""
from backend import db
from backend.ai_assistant import (
    DeepSeekProvider, LlmfProvider, OpenAICompatProvider, OpenRouterProvider,
    StubProvider, _stub_advice, build_prompt, generate_advice,
    get_provider, get_providers,
)
from backend.models import (Project, Task, TaskPriority, TaskStatus, User)
from tests.conftest import auth_header, login


def _seed_in_progress_task(app, title='Срочно починить API',
                           priority=TaskPriority.HIGH):
    """Создаёт проект + задачу «в работе» для worker. Возвращает task.id."""
    with app.app_context():
        worker = User.query.filter_by(username='worker').first()
        manager = User.query.filter_by(username='manager').first()
        proj = Project(name='Alpha', created_by=manager.id)
        db.session.add(proj)
        db.session.commit()
        t = Task(title=title, status=TaskStatus.IN_PROGRESS, priority=priority,
                 project_id=proj.id, assigned_to=worker.id,
                 created_by=manager.id)
        db.session.add(t)
        db.session.commit()
        return t.id


# =====================================================================
# Фабрика провайдеров
# =====================================================================

def test_get_provider_stub_in_testing(app):
    """TestingConfig → первый провайдер StubProvider (без сети)."""
    assert isinstance(get_provider(app), StubProvider)


def test_get_providers_stub_only_in_testing(app):
    """TestingConfig → цепочка из одного StubProvider."""
    chain = get_providers(app)
    assert len(chain) == 1
    assert isinstance(chain[0], StubProvider)


def test_get_providers_auto_without_keys(app):
    """'auto' без API-ключей → [LlmfProvider, StubProvider]."""
    # В TestingConfig стоит 'stub' — переопределим на auto и чистое окружение.
    old = app.config['LLM_PROVIDER']
    old_ds = app.config.get('DEEPSEEK_API_KEY')
    old_or = app.config.get('OPENROUTER_API_KEY')
    app.config['LLM_PROVIDER'] = 'auto'
    app.config['DEEPSEEK_API_KEY'] = None
    app.config['OPENROUTER_API_KEY'] = None
    try:
        chain = get_providers(app)
    finally:
        app.config['LLM_PROVIDER'] = old
        app.config['DEEPSEEK_API_KEY'] = old_ds
        app.config['OPENROUTER_API_KEY'] = old_or
    # Без ключей DeepSeek/OpenRouter пропускаются → остаётся llmf + stub.
    assert len(chain) == 2
    assert isinstance(chain[0], LlmfProvider)
    assert isinstance(chain[1], StubProvider)


def test_get_providers_auto_with_deepseek_key(app):
    """'auto' + DEEPSEEK_API_KEY → цепочка начинается с DeepSeekProvider."""
    old = app.config['LLM_PROVIDER']
    app.config['LLM_PROVIDER'] = 'auto'
    app.config['DEEPSEEK_API_KEY'] = 'sk-test-fake'
    try:
        chain = get_providers(app)
    finally:
        app.config['LLM_PROVIDER'] = old
        app.config['DEEPSEEK_API_KEY'] = None
    names = [p.name for p in chain]
    assert 'deepseek' in names
    assert isinstance(chain[0], DeepSeekProvider)
    assert isinstance(chain[-1], StubProvider)  # stub замыкает


def test_get_providers_auto_with_openrouter_key(app):
    """'auto' + OPENROUTER_API_KEY → в цепочке есть OpenRouterProvider."""
    old = app.config['LLM_PROVIDER']
    app.config['LLM_PROVIDER'] = 'auto'
    app.config['OPENROUTER_API_KEY'] = 'sk-or-test-fake'
    try:
        chain = get_providers(app)
    finally:
        app.config['LLM_PROVIDER'] = old
        app.config['OPENROUTER_API_KEY'] = None
    names = [p.name for p in chain]
    assert 'openrouter' in names
    assert isinstance(chain[-1], StubProvider)


def test_get_providers_explicit_deepseek(app):
    """'deepseek' → цепочка [DeepSeekProvider, StubProvider] (без llmf)."""
    old = app.config['LLM_PROVIDER']
    app.config['LLM_PROVIDER'] = 'deepseek'
    app.config['DEEPSEEK_API_KEY'] = 'sk-test-fake'
    try:
        chain = get_providers(app)
    finally:
        app.config['LLM_PROVIDER'] = old
        app.config['DEEPSEEK_API_KEY'] = None
    assert len(chain) == 2
    assert isinstance(chain[0], DeepSeekProvider)
    assert isinstance(chain[1], StubProvider)


def test_deepseek_provider_defaults(app):
    """DeepSeekProvider: корректные base_url и модель по умолчанию."""
    p = DeepSeekProvider(api_key='sk-test')
    assert p.base_url == 'https://api.deepseek.com/v1'
    assert p.default_model == 'deepseek-chat'
    assert p.api_key == 'sk-test'


def test_openrouter_provider_defaults(app):
    """OpenRouterProvider: корректные base_url, free-модель, доп. заголовки."""
    p = OpenRouterProvider(api_key='sk-or-test')
    assert p.base_url == 'https://openrouter.ai/api/v1'
    assert p.default_model == 'z-ai/glm-5.3:free'
    assert p.extra_headers is not None
    assert 'HTTP-Referer' in p.extra_headers


# =====================================================================
# Промпт и stub-эвристика
# =====================================================================

def test_generate_advice_empty_tasks(app):
    with app.app_context():
        u = User.query.filter_by(username='worker').first()
        advice, provider, model = generate_advice(app, u, [])
    assert provider == 'none'
    assert advice  # непустая подсказка


def test_stub_advice_mentions_top_task(app):
    """Эвристика советует задачу с высоким приоритетом — её заголовок в ответе."""
    with app.app_context():
        worker = User.query.filter_by(username='worker').first()
        manager = User.query.filter_by(username='manager').first()
        proj = Project(name='Alpha', created_by=manager.id)
        db.session.add(proj)
        db.session.commit()
        t = Task(title='Срочно починить API', status=TaskStatus.IN_PROGRESS,
                 priority=TaskPriority.HIGH, project_id=proj.id,
                 assigned_to=worker.id, created_by=manager.id)
        db.session.add(t)
        db.session.commit()
        advice = _stub_advice(worker, [t])
    assert 'Срочно починить API' in advice


def test_build_prompt_includes_titles(app):
    _seed_in_progress_task(app, title='Срочно починить API')
    with app.app_context():
        worker = User.query.filter_by(username='worker').first()
        t = Task.query.filter_by(title='Срочно починить API').first()
        prompt = build_prompt(worker, [t])
    assert 'Срочно починить API' in prompt
    assert 'high' in prompt


# =====================================================================
# Fallback-логика generate_advice
# =====================================================================

def test_generate_advice_fallback_to_stub_on_failure(app, monkeypatch):
    """Все реальные провайдеры упали → fallback на stub-эвристику.

    Подменяем LlmfProvider.analyze, чтобы он поднимал ошибку —
    generate_advice должен пойти дальше по цепочке до stub.
    """
    _seed_in_progress_task(app, title='Срочно починить API')
    old = app.config['LLM_PROVIDER']
    app.config['LLM_PROVIDER'] = 'llmf'  # только llmf + stub
    app.config['DEEPSEEK_API_KEY'] = None
    app.config['OPENROUTER_API_KEY'] = None

    def _boom(self, prompt):
        raise RuntimeError('simulated llmf failure')

    monkeypatch.setattr(LlmfProvider, 'analyze', _boom)
    try:
        with app.app_context():
            worker = User.query.filter_by(username='worker').first()
            t = Task.query.filter_by(title='Срочно починить API').first()
            advice, provider, model = generate_advice(app, worker, [t])
    finally:
        app.config['LLM_PROVIDER'] = old
    # провайдер упал → fallback на stub-эвристику (название stub(fallback)).
    assert provider == 'stub(fallback)'
    assert model == 'heuristic'
    assert 'Срочно починить API' in advice  # stub упоминает заголовок


def test_generate_advice_uses_real_provider_on_success(app, monkeypatch):
    """Если первый провайдер ответил — его имя возвращается, stub не нужен."""
    _seed_in_progress_task(app, title='Срочно починить API')
    old = app.config['LLM_PROVIDER']
    app.config['LLM_PROVIDER'] = 'llmf'
    app.config['DEEPSEEK_API_KEY'] = None
    app.config['OPENROUTER_API_KEY'] = None

    def _ok(self, prompt):
        self.last_model = 'test-model-42'
        return 'Начните с задачи X, потому что у неё высокий приоритет.'

    monkeypatch.setattr(LlmfProvider, 'analyze', _ok)
    try:
        with app.app_context():
            worker = User.query.filter_by(username='worker').first()
            t = Task.query.filter_by(title='Срочно починить API').first()
            advice, provider, model = generate_advice(app, worker, [t])
    finally:
        app.config['LLM_PROVIDER'] = old
    assert provider == 'llmf'
    assert model == 'test-model-42'
    assert 'задачи X' in advice


# =====================================================================
# Эндпоинт POST /api/ai/advice
# =====================================================================

def test_advice_endpoint_requires_auth(client):
    """Без токена → 401."""
    r = client.post('/api/ai/advice')
    assert r.status_code == 401


def test_advice_endpoint_no_in_progress_tasks(app, client):
    """У worker нет задач «в работе» → provider 'none'."""
    tok = login(client, 'worker', 'worker123').get_json()['access_token']
    r = client.post('/api/ai/advice', headers=auth_header(tok))
    assert r.status_code == 200
    data = r.get_json()
    assert data['provider'] == 'none'
    assert data['tasks_analyzed'] == 0


def test_advice_endpoint_returns_stub_advice(app, client):
    """Реальные задачи из БД → stub-совет упоминает заголовок задачи.

    TestingConfig.LLM_PROVIDER='stub' → эндпоинт отдаёт stub-эвристику
    без обращения к сети.
    """
    _seed_in_progress_task(app, title='Срочно починить API')
    tok = login(client, 'worker', 'worker123').get_json()['access_token']
    r = client.post('/api/ai/advice', headers=auth_header(tok))
    assert r.status_code == 200
    data = r.get_json()
    assert data['provider'] == 'stub'
    assert data['tasks_analyzed'] == 1
    assert 'Срочно починить API' in data['advice']
    # В ответе возвращаются и сами задачи (для прозрачности).
    assert data['tasks'][0]['title'] == 'Срочно починить API'
