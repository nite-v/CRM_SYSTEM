# D05 M4 — ИИ-ассистент: настройка и диагностика

## Что изменилось

Изначально модуль ИИ использовал **только** библиотеку `llmf` (LLMFree), которая
обращается к бесплатным keyless-эндпоинтам. В России эти эндпоинты ненадёжны:
из логов видно, что все 4 провайдера `llmf` упали одновременно (403 / 500 /
429 / timeout), и модуль уходил в `stub`-эвристику — то есть реальный ИИ не
работал.

Теперь `ai_assistant.py` использует **мультипровайдерную цепочку**:

```
DeepSeek → OpenRouter → llmf → stub
```

Провайдеры пробуются по очереди, пока один не ответит. Достаточно задать
**один** API-ключ (DeepSeek **или** OpenRouter) — и совет будет работать через
надёжный API, который не заблокирован в РФ и не требует VPN. Без ключей
остаётся `llmf` (иногда срабатывает) и `stub` (всегда работает, офлайн).

## Почему DeepSeek / OpenRouter, а не OpenAI

- **OpenAI** заблокирован в РФ — без VPN не работает, а VPN для учебного
  проекта использовать нельзя.
- **DeepSeek** — китайский провайдер, API (`api.deepseek.com`) доступен из РФ
  напрямую. Дешёвый (~$0.27 за 1M токенов `deepseek-chat`), надёжный, новый
  аккаунт получает бесплатный кредит.
- **OpenRouter** — агрегатор моделей (`openrouter.ai`), доступен из РФ. Есть
  бесплатные модели (`z-ai/glm-5.3:free`, `nvidia/nemotron-...-a55b:free`,
  `google/gemma-4-31b-it:free` и др.) — ключ бесплатный, free-модели $0.
- **llmf** оставлен как keyless-fallback — без регистрации, но ненадёжный.

Все три (DeepSeek, OpenRouter, llmf) работают **без локальной модели** —
запросы идут по HTTP к удалённым API.

## Быстрая настройка (рекомендуется OpenRouter — бесплатно)

1. Зарегистрируйтесь на https://openrouter.ai (вход через Google/GitHub).
2. Перейдите на https://openrouter.ai/keys и создайте ключ (бесплатно).
3. Скопируйте `.env.example` в `.env` в корне проекта:
   ```bash
   cp .env.example .env
   ```
4. Вставьте ключ в `.env`:
   ```env
   LLM_PROVIDER=auto
   OPENROUTER_API_KEY=sk-or-v1-...ваш_ключ...
   OPENROUTER_MODEL=z-ai/glm-5.3:free
   ```
5. Проверьте, что провайдер отвечает:
   ```bash
   python scripts/check_ai_providers.py
   ```
   Должно быть:
   ```
   OpenRouter         [ OK ]  модель=z-ai/glm-5.3:free за 2.1s: ...
   ```

Всё. Кнопка «Совет от ИИ» на дашборде будет давать ответы от реальной LLM
(GLM через OpenRouter), а не stub-эвристику.

## Альтернатива: DeepSeek (почти бесплатно)

Если OpenRouter по какой-то причине недоступен, DeepSeek — отличный вариант:

1. Регистрация: https://platform.deepseek.com
2. Ключ: https://platform.deepseek.com/api_keys
3. В `.env`:
   ```env
   LLM_PROVIDER=auto
   DEEPSEEK_API_KEY=sk-...ваш_ключ...
   DEEPSEEK_MODEL=deepseek-chat
   ```
4. Проверка: `python scripts/check_ai_providers.py`

`deepseek-chat` стоит ~$0.27 за 1M входных и ~$1.10 за 1M выходных токенов.
Для курсового проекта это буквально центы за сотни запросов.

## Без API-ключей (только llmf + stub)

Если регистрация невозможна, оставьте `LLM_PROVIDER=auto` без ключей —
цепочка сократится до `[llmf, stub]`. `llmf` иногда срабатывает (зависит от
доступности бесплатных эндпоинтов в данный момент), при сбое — `stub`.

**Для демо это не рекомендуется**: `llmf` может упасть прямо во время
презентации, и совет будет от `stub(fallback)`, что видно в модалке
(`провайдер: stub(fallback)`).

## Режимы `LLM_PROVIDER`

| Значение       | Цепочка провайдеров                          |
|----------------|----------------------------------------------|
| `auto`         | DeepSeek → OpenRouter → llmf → stub (по умолчанию) |
| `deepseek`     | DeepSeek → stub                              |
| `openrouter`   | OpenRouter → stub                            |
| `llmf`         | llmf → stub (как было до этого патча)       |
| `stub`         | только stub (тесты)                          |

## Диагностика

```bash
# 1. Проверить, какие провайдеры отвечают прямо сейчас:
python scripts/check_ai_providers.py

# 2. Посмотреть логи приложения — какой провайдер сработал/упал:
tail -f app.log | grep LLM

# 3. В модалке «Совет от ИИ» в строке мета показан провайдер и модель:
#    "провайдер: deepseek · модель: deepseek-chat · задач в работе: 3"
#    Если "провайдер: stub(fallback)" — все реальные провайдеры упали.
```

## Переменные окружения (`.env`)

| Переменная             | По умолчанию            | Описание |
|------------------------|-------------------------|----------|
| `LLM_PROVIDER`         | `auto`                  | режим выбора провайдера |
| `DEEPSEEK_API_KEY`     | —                       | ключ DeepSeek (платный, дешёвый) |
| `DEEPSEEK_MODEL`       | `deepseek-chat`         | модель DeepSeek |
| `OPENROUTER_API_KEY`   | —                       | ключ OpenRouter (free-модели $0) |
| `OPENROUTER_MODEL`     | `z-ai/glm-5.3:free`     | free-модель OpenRouter |
| `LLMF_MODEL`           | `best`                  | alias для llmf |

## Структура кода

```
backend/ai_assistant.py
├── LLMProvider            # интерфейс: analyze(prompt) -> str
├── StubProvider           # офлайн-эвристика (всегда работает)
├── OpenAICompatProvider   # базовый класс для OpenAI-совместимых API
│   ├── DeepSeekProvider   # api.deepseek.com/v1
│   └── OpenRouterProvider  # openrouter.ai/api/v1
├── LlmfProvider           # keyless, через llmf.chat()
├── get_providers(app)     # цепочка по конфигу/env
├── build_prompt(user, tasks)
├── _stub_advice(user, tasks)
└── generate_advice(app, user, tasks)  # оркестратор: пробует по цепочке
```

## Тесты

```bash
pytest tests/test_ai.py -v
```

Тесты идут в режиме `stub` (офлайн, без сети). Покрывают:
- фабрику провайдеров (цепочка в `auto`, одиночные режимы, проверка ключей);
- fallback на stub при сбое реального провайдера;
- выбор успешного провайдера;
- эндпоинт `POST /api/ai/advice` ( auth, RBAC, содержимое ответа).
