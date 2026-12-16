"""ИИ-ассистент: анализ приоритетов задач пользователя (D05 M4).

Мультипровайдерная архитектура: совет формируется по цепочке провайдеров,
каждый из которых пробуется по очереди, пока один не ответит. Это решает
главную проблему ``llmf`` в РФ — все его бесплатные keyless-эндпоинты могут
одновременно лежать (403/500/429/timeout). С цепочкой достаточно одного
рабочего провайдера.

Цепочка в режиме ``auto`` (по умолчанию):
  1. **DeepSeek** — если задан ``DEEPSEEK_API_KEY``. Китайский провайдер,
     API не заблокирован в РФ, надёжный, очень дешёвый (~$0.27/1M токенов).
     Регистрация: https://platform.deepseek.com — новый аккаунт получает
     бесплатный кредит.
  2. **OpenRouter** — если задан ``OPENROUTER_API_KEY``. Агрегатор моделей,
     работает в РФ без VPN, есть бесплатные модели (z-ai/glm-5.3:free и др.).
     Регистрация: https://openrouter.ai — ключ бесплатный, free-модели $0.
  3. **llmf (LLMFree)** — keyless, без регистрации. Ненадёжный в РФ, но
     иногда срабатывает. Оставлен как «последняя попытка без ключа».
  4. **stub** — детерминированная офлайн-эвристика (просрочка → приоритет →
     близость дедлайна). Гарантированно работает, основа для тестов.

Можно зафиксировать один провайдер через ``LLM_PROVIDER``:
'auto' (цепочка), 'deepseek', 'openrouter', 'llmf', 'stub'.

Все провайдеры OpenAI-совместимы по формату запроса/ответа, кроме llmf
(у него свой Reply-объект) и stub (вовсе без сети). Добавить нового
провайдера — один класс с методом ``analyze(prompt) -> str``.
"""
import datetime
import logging
import os
from datetime import timezone

log = logging.getLogger('crm.ai')

_PRIO_RANK = {'high': 3, 'medium': 2, 'low': 1}

# Системный промпт — задаёт «роль» модели (как в рабочем проекте chat-widget).
# Попадает в messages[0] как {"role":"system","content":...} — так модель
# чётче отделяет инструкцию от данных пользователя.
SYSTEM_PROMPT = (
    'Ты — ИИ-ассистент CRM-системы для управления задачами. '
    'Помогаешь сотруднику спланировать день: анализируешь задачи '
    '«в работе» и советуешь, с какой начать. '
    'Отвечай на русском, кратко и по делу, 4–6 предложений. '
    'Опирайся на приоритет и дедлайн из контекста.'
)

def _naive_utcnow():
    """Naive UTC — чтобы сравнивать с deadline, который SQLite хранит без tz."""
    return datetime.datetime.now(timezone.utc).replace(tzinfo=None)


# =====================================================================
# Интерфейс и провайдеры
# =====================================================================

class LLMProvider:
    """Интерфейс провайдера LLM."""
    name = 'base'
    last_model = None

    def analyze(self, prompt: str) -> str:
        raise NotImplementedError


class StubProvider(LLMProvider):
    """Офлайн-эвристика: просрочка → приоритет → близость дедлайна.

    Даёт осмысленный совет без какого-либо LLM — для тестов и как
    последний fallback. Основная логика — в ``_stub_advice``.
    """
    name = 'stub'

    def analyze(self, prompt: str) -> str:
        return ('Совет: начните с задачи с ближайшим дедлайном и высоким '
                'приоритетом, затем переходите к остальным.')


class OpenAICompatProvider(LLMProvider):
    """Базовый класс для OpenAI-совместимых API (DeepSeek, OpenRouter).

    Все они принимают POST /chat/completions с JSON
    ``{"model","messages":[...],"max_tokens","temperature"}`` и возвращают
    ``{"choices":[{"message":{"content":"..."}}],"model":"..."}``.
    Использует ``requests`` (уже есть в зависимостях). Подкласс задаёт
    ``base_url``, ``api_key`` и дефолтную ``model``.
    """
    name = 'openai-compat'
    base_url = ''
    default_model = ''
    extra_headers = None  # доп. заголовки (OpenRouter: HTTP-Referer, X-Title)

    def __init__(self, api_key, model=None, max_tokens=512, timeout=25,
                 temperature=0.3):
        self.api_key = api_key
        self.model = model or self.default_model
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.temperature = temperature
        self.last_model = None

    def analyze(self, prompt: str) -> str:
        import requests
        url = self.base_url.rstrip('/') + '/chat/completions'
        headers = {
            'Authorization': 'Bearer ' + self.api_key,
            'Content-Type': 'application/json',
        }
        if self.extra_headers:
            headers.update(self.extra_headers)
        payload = {
            'model': self.model,
            'messages': [
                {'role': 'system',
                 'content': ('Ты — ИИ-ассистент CRM-системы для управления '
                             'задачами. Отвечай на русском, кратко и по делу, '
                             '4–6 предложений.')},
                {'role': 'user', 'content': prompt},
            ],
            'max_tokens': self.max_tokens,
            'temperature': self.temperature,
        }
        resp = requests.post(url, json=payload, headers=headers,
                             timeout=self.timeout)
        if resp.status_code != 200:
            # Краткий сниппет тела — для логов, без полного дампа.
            snippet = resp.text[:200].replace('\n', ' ')
            raise RuntimeError('HTTP %d: %s' % (resp.status_code, snippet))
        data = resp.json()
        choices = data.get('choices') or []
        if not choices:
            raise ValueError('пустой choices в ответе')
        text = (choices[0].get('message', {}).get('content') or '').strip()
        if not text:
            raise ValueError('пустой ответ модели')
        self.last_model = data.get('model') or self.model
        return text


class DeepSeekProvider(OpenAICompatProvider):
    """DeepSeek API — работает в РФ без VPN, надёжный, дешёвый.

    Регистрация и ключ: https://platform.deepseek.com/api_keys
    Модель по умолчанию ``deepseek-chat`` — универсальная, ~$0.27/1M токенов.
    """
    name = 'deepseek'
    base_url = 'https://api.deepseek.com/v1'
    default_model = 'deepseek-chat'

class SiliconFlowProvider(OpenAICompatProvider):
    """SiliconFlow — агрегатор моделей, OpenAI-совместимый, есть бесплатные модели."""
    name = 'siliconflow'
    base_url = 'https://api.siliconflow.com/v1'  # для аккаунтов из Китая
    # Для глобальных аккаунтов используйте: https://api.siliconflow.com/v1
    default_model = 'Qwen/Qwen3-8B'  # одна из бесплатных моделей

class OpenRouterProvider(OpenAICompatProvider):
    """OpenRouter — агрегатор моделей, работает в РФ, есть free-модели.

    Регистрация и ключ: https://openrouter.ai/keys
    Бесплатные модели (pricing prompt=0 completion=0):
      z-ai/glm-5.3:free, meta/muse-ember-1.1:free,
      nvidia/nemotron-3-ultra-550b-a55b:free, google/gemma-4-31b-it:free ...
    Дефолт — ``z-ai/glm-5.3:free`` (GLM, сильная модель, бесплатно).
    """
    name = 'openrouter'
    base_url = 'https://openrouter.ai/api/v1'
    default_model = 'z-ai/glm-5.3:free'
    extra_headers = {
        'HTTP-Referer': 'https://github.com/nite-v/CRM_SYSTEM',
        'X-Title': 'CRM System (D05 M4)',
    }


class LlmfProvider(LLMProvider):
    """Реальная LLM через llmf (LLMFree): keyless, авто-фолбэк провайдеров.

    Интеграция повторяет рабочий проект chat-widget/service.py 1:1 —
    используется класс ``LLMF()`` и OpenAI-совместимый метод
    ``chat.completions.create()`` с массивом ``messages`` (system + user),
    а НЕ функциональный ``llmf.chat(prompt)``. На практике классический
    вызов stabильнее: библиотека сама перебирает провайдеров и возвращает
    объект с ``.model`` и ``.choices[0].message.content``.

    Keyless (без API-ключа), работает в РФ без VPN (когда эндпоинты живы).
    В РФ бесплатные эндпоинты ненадёжны (403/500/429/timeout) —
    поэтому llmf стоит ПОСЛЕДНИМ в цепочке, перед stub.
    """
    name = 'llmf'

    def __init__(self, model, max_tokens, timeout, deadline, max_attempts=6,
                 temperature=0.3):
        self.model = model
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.deadline = deadline
        self.max_attempts = max_attempts
        self.temperature = temperature
        self.last_model = None
        self.last_provider = None

    def _make_client(self):
        """Создаёт клиент LLMF с таймаутами (как в рабочем проекте, но короче).

        ``LLMF()`` принимает: model, timeout, deadline, max_attempts,
        max_tokens, temperature, routing. ``llmf.configure()`` НЕ вызываем —
        клиент изолирован, его настройки не утекают в другие модули.
        """
        from llmf import LLMF
        return LLMF(
            model=self.model or None,        # None/'best' — авто-перебор
            timeout=self.timeout,            # секунд на один HTTP-запрос
            deadline=self.deadline,          # общий бюджет (все фолбэки)
            max_attempts=self.max_attempts,  # сколько провайдеров перебрать
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            routing='ranked',                # дефолт llmf, как в рабочем проекте
        )

    def analyze(self, prompt: str) -> str:
        import threading

        client = self._make_client()
        # messages — как в рабочем service.py: system-промпт + user-контент.
        messages = [
            {'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user', 'content': prompt},
        ]

        box = {}

        def _run():
            try:
                box['reply'] = client.chat.completions.create(
                    model=self.model or 'best',
                    messages=messages,
                    temperature=self.temperature,
                )
            except BaseException as e:  # noqa: BLE001 — проброс наружу
                box['error'] = e

        # Жёсткий кап на время вызова: daemon-поток + join(deadline).
        # Даже если llmf завис на медленном эндпоинте, /api/ai/advice
        # ответит за self.deadline секунд (далее — fallback).
        th = threading.Thread(target=_run, daemon=True, name='llmf-call')
        th.start()
        th.join(self.deadline)
        if th.is_alive():
            raise TimeoutError('LLM не ответил за %d c' % self.deadline)
        if 'error' in box:
            raise box['error']

        response = box['reply']
        # OpenAI-совместимый ответ: choices[0].message.content
        text = (response.choices[0].message.content or '').strip()
        if not text:
            raise ValueError('пустой ответ модели')
        self.last_model = getattr(response, 'model', None) or self.model or '?'
        # В response.model обычно «kilo-openrouter/nvidia/...» — провайдер+модель.
        if '/' in (self.last_model or ''):
            self.last_provider = self.last_model.split('/', 1)[0]
        return text

# =====================================================================
# Фабрика провайдеров
# =====================================================================

def _env(name):
    """Безопасное чтение env-переменной (None если пусто)."""
    v = os.environ.get(name)
    return v.strip() if v and v.strip() else None


def _make_deepseek(app) -> DeepSeekProvider | None:
    key = app.config.get('DEEPSEEK_API_KEY') or _env('DEEPSEEK_API_KEY')
    if not key:
        return None
    return DeepSeekProvider(
        api_key=key,
        model=app.config.get('DEEPSEEK_MODEL') or DeepSeekProvider.default_model,
        max_tokens=app.config.get('LLMF_MAX_TOKENS', 512),
        timeout=app.config.get('DEEPSEEK_TIMEOUT', 25),
        temperature=app.config.get('LLM_TEMPERATURE', 0.3),
    )

def _make_siliconflow(app) -> SiliconFlowProvider | None:
    key = app.config.get('SILICONFLOW_API_KEY') or _env('SILICONFLOW_API_KEY')
    if not key:
        return None
    return SiliconFlowProvider(
        api_key=key,
        model=app.config.get('SILICONFLOW_MODEL') or SiliconFlowProvider.default_model,
        max_tokens=app.config.get('LLMF_MAX_TOKENS', 512),
        timeout=app.config.get('SILICONFLOW_TIMEOUT', 25),
        temperature=app.config.get('LLM_TEMPERATURE', 0.3),
    )

def _make_openrouter(app) -> OpenRouterProvider | None:
    key = app.config.get('OPENROUTER_API_KEY') or _env('OPENROUTER_API_KEY')
    if not key:
        return None
    return OpenRouterProvider(
        api_key=key,
        model=app.config.get('OPENROUTER_MODEL')
        or OpenRouterProvider.default_model,
        max_tokens=app.config.get('LLMF_MAX_TOKENS', 512),
        timeout=app.config.get('OPENROUTER_TIMEOUT', 25),
        temperature=app.config.get('LLM_TEMPERATURE', 0.3),
    )


def _make_llmf(app) -> LlmfProvider:
    return LlmfProvider(
        model=app.config.get('LLMF_MODEL', 'pollinations/openai'),
        max_tokens=app.config.get('LLMF_MAX_TOKENS', 512),
        timeout=app.config.get('LLMF_TIMEOUT', 8),
        deadline=app.config.get('LLMF_DEADLINE', 15),
        max_attempts=app.config.get('LLMF_MAX_ATTEMPTS', 6),
        temperature=app.config.get('LLM_TEMPERATURE', 0.3),
    )


def get_providers(app) -> list:
    """Возвращает упорядоченный список провайдеров для текущего конфига.

    В режиме ``auto`` (по умолчанию) — цепочка из всех доступных:
    DeepSeek (если ключ задан) → OpenRouter (если ключ задан) → llmf → stub.
    В режимах ``deepseek``/``openrouter``/``llmf`` — только указанный + stub.
    В режиме ``stub`` — только stub (тесты).
    """
    name = (app.config.get('LLM_PROVIDER') or 'auto').lower()

    if name == 'stub':
        return [StubProvider()]

    chain = []
    if name in ('auto', 'deepseek'):
        p = _make_deepseek(app)
        if p:
            chain.append(p)
    if name in ('auto', 'openrouter'):
        p = _make_openrouter(app)
        if p:
            chain.append(p)
    if name in ('auto', 'siliconflow'):
        p = _make_siliconflow(app)
        if p:
            chain.append(p)
    if name in ('auto', 'llmf'):
        chain.append(_make_llmf(app))

    # stub всегда замыкает цепочку — фича работает даже без сети/ключей.
    chain.append(StubProvider())
    return chain


def get_provider(app) -> LLMProvider:
    """Совместимость со старым кодом: первый провайдер цепочки.

    В TestingConfig (LLM_PROVIDER='stub') → StubProvider.
    В 'auto' без ключей → LlmfProvider (первый реальный) — но generate_advice
    всё равно пробует всю цепочку. Используется только в тестах.
    """
    return get_providers(app)[0]


# =====================================================================
# Промпт и stub-эвристика
# =====================================================================

def build_prompt(user, tasks) -> str:
    """Текстовый промпт для LLM на основе задач пользователя."""
    lines = [
        f'Пользователь: {user.username} (роль: {user.role.value}).',
        'Задачи в статусе «в работе» — проанализируй приоритеты:',
        '',
    ]
    for i, t in enumerate(tasks, 1):
        lines.append(f'{i}. {t.title}')
        lines.append(f'   приоритет: {t.priority.value}')
        lines.append('   дедлайн: '
                     + (t.deadline.strftime('%Y-%m-%d') if t.deadline else 'нет'))
        lines.append(f'   проект: {t.project.name if t.project else "—"}')
        if t.description:
            lines.append(f'   описание: {t.description}')
        lines.append('')
    lines.append('Дай рекомендацию на русском, 4–6 предложений: с какой задачи '
                 'начать день и почему.')
    return '\n'.join(lines)


def _stub_advice(user, tasks) -> str:
    """Основная офлайн-эвристика по списку задач (без LLM)."""
    now = _naive_utcnow()

    def overdue(t):
        return bool(t.deadline) and t.deadline < now

    def prio(t):
        return _PRIO_RANK.get(t.priority.value, 2)

    def deadline_key(t):
        if not t.deadline:
            return float('inf')
        return t.deadline.timestamp()

    ranked = sorted(tasks, key=lambda t: (not overdue(t), -prio(t), deadline_key(t)))
    top = ranked[0]
    head = (f'Начните с «{top.title}» — приоритет {top.priority.value.upper()}'
            + (', она просрочена!' if overdue(top)
               else (f', дедлайн {top.deadline.strftime("%Y-%m-%d")}'
                     if top.deadline else ', без жёсткого дедлайна')))
    lines = [
        f'{user.username}, вот совет по приоритетам на сегодня:',
        '',
        '▶ ' + head,
    ]
    if len(ranked) > 1:
        nxt = ranked[1]
        lines.append('  Затем — «' + nxt.title + '» (' + nxt.priority.value
                     + ', ' + (nxt.deadline.strftime('%Y-%m-%d')
                               if nxt.deadline else 'без дедлайна') + ').')
    overdue_n = sum(1 for t in tasks if overdue(t))
    if overdue_n:
        lines.append('')
        lines.append(f'⚠ Просрочено задач: {overdue_n}. '
                     'Разберитесь с ними в первую очередь.')
    lines.append('')
    lines.append('Обоснование: сортировка по просрочке → приоритету → '
                 'близости дедлайна. Сфокусируйтесь на одной задаче, '
                 'чтобы довести её до Done.')
    return '\n'.join(lines)


# =====================================================================
# Оркестратор: пробует провайдеров по цепочке
# =====================================================================

def generate_advice(app, user, tasks):
    """Возвращает ``(advice, provider_name, model)``.

    Пробует провайдеров по цепочке (DeepSeek → OpenRouter → llmf → stub),
    пока один не ответит. Каждый сбой логируется. stub замыкает цепочку,
    поэтому фича всегда работает — даже без сети и API-ключей.
    """
    if not tasks:
        msg = ('У вас нет задач в статусе «в работе». '
               'Возьмите новую задачу из колонки Todo.')
        return msg, 'none', None

    providers = get_providers(app)
    prompt = build_prompt(user, tasks)

    # stub — последний; вынесем отдельно, чтобы отличить «настоящий fallback»
    # от «явного stub-режима в тестах».
    stub = providers[-1] if isinstance(providers[-1], StubProvider) else None
    real_providers = providers[:-1] if stub else providers

    # Если реальных провайдеров нет (только stub) — сразу stub-эвристика.
    if not real_providers:
        return _stub_advice(user, tasks), stub.name, 'heuristic'

    failures = []
    for provider in real_providers:
        try:
            text = provider.analyze(prompt)
            return (text, provider.name,
                    provider.last_model or app.config.get('LLM_MODEL', '?'))
        except Exception as e:  # noqa: BLE001 — любой сбой → следующий
            failures.append('%s: %s' % (provider.name, str(e)[:120]))
            log.warning('LLM-провайдер %s упал (%s) — пробую следующий',
                        provider.name, e)

    # Все реальные провайдеры упали — fallback на stub-эвристику.
    log.warning('Все LLM-провайдеры упали [%s] — fallback на stub-эвристику',
                '; '.join(failures))
    return _stub_advice(user, tasks), 'stub(fallback)', 'heuristic'
