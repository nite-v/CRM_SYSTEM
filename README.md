# CRM-система для управления задачами

Аналог Trello / Jira с упором на аналитику и ИИ-помощника.
Проект собирается по модулям (D01, D02, …) — каждый модуль отдельный этап разработки.

## Роли пользователей

| Роль | Назначение |
| --- | --- |
| **Admin** (Администратор) | Управляет сотрудниками: создаёт, удаляет, назначает роли. |
| **Manager** (Менеджер) | Создаёт проекты, ставит задачи сотрудникам, устанавливает дедлайны. |
| **Worker** (Исполнитель) | Видит только свои задачи, меняет статусы (Todo → In Progress → Done), прикрепляет файлы. |

## Стек

- **Backend:** Python 3, Flask, SQLAlchemy
- **База данных:** SQLite
- **Frontend:** HTML, CSS, JavaScript (Fetch API, DOM, Drag-and-Drop)
- **ИИ:** локальная LLM для анализа задач и рекомендаций
- **Тестирование:** PyTest

## Структура проекта

```
crm-system/
├── backend/            # Логика приложения (БД, API, маршруты)
│   ├── __init__.py     # Фабрика приложения (create_app) + расширения
│   ├── config.py       # Конфигурации (dev / prod / testing)
│   ├── utils.py        # Хелпер wants_json() (D03)
│   ├── decorators.py   # login_required / role_required / … (D03)
│   ├── auth.py         # Blueprint /auth — регистрация и вход (D03)
│   ├── models.py       # Модели БД: User, Project, Task, Comment (D02)
│   └── admin.py        # Blueprint /admin — RBAC-демонстрация (D03)
├── templates/          # HTML-шаблоны Jinja2
│   └── index.html      # Приветственная страница
│   └── auth/           # Формы входа и регистрации (D03)
│       ├── login.html
│       └── register.html
├── static/             # Статика (CSS, JS, изображения)
│   ├── css/
│   └── js/
├── tests/              # Unit-тесты (PyTest)
│   ├── conftest.py     # Фикстуры: app, client, seed-пользователи (D03)
│   └── test_auth.py    # Тесты аутентификации и RBAC (D03)
├── db/
│   └── seed.sql        # Тестовые данные (одноразовая загрузка, D02)
├── docs/
│   └── ER-diagram.md   # ER-диаграмма (Mermaid, D02)
├── instance/           # Локальная БД и секреты (в .gitignore)
├── run.py              # Точка входа: запуск Flask-сервера
├── requirements.txt    # Зависимости проекта
└── .gitignore
```

## Инициализация БД (D02)

Таблицы создаются автоматически при первом запуске приложения
(`db.create_all()` в режиме разработки, идемпотентно — данные не затирает).
Затем один раз загрузите тестовые данные из SQL-файла:

```bash
python run.py                          # первый запуск создаёт таблицы (затем можно Ctrl+C)
sqlite3 instance/crm.db < db/seed.sql  # одноразовая загрузка тестовых данных
```

В БД появятся: 1 админ, 2 менеджера, 3 исполнителя, 2 проекта, 6 задач,
3 комментария и 6 связей «участник проекта» (M:N).
Пароли: `admin123` / `manager123` / `worker123` (хранятся хэшами).
Файл БД: `instance/crm.db`.

## Установка и запуск

1. Создать виртуальное окружение:

   ```bash
   python3 -m venv venv
   source venv/bin/activate        # Linux / macOS
   # venv\Scripts\activate         # Windows
   ```

2. Установить зависимости:

   ```bash
   pip install -r requirements.txt
   ```

3. Запустить сервер:

   ```bash
   python run.py
   ```

4. Открыть в браузере: <http://127.0.0.1:5000>

## Текущий прогресс

- **D01 — Настройка окружения и архитектура** ✅ — виртуальное окружение,
  зависимости, модульная структура папок, `.gitignore`, минимальный Flask-сервер
  с приветственной страницей.
- **D02 — Проектирование БД и ER-диаграмма** ✅ — модели User, Project, Task,
  Comment (SQLAlchemy), связи 1:N и M:N, ER-диаграмма в `docs/ER-diagram.md`,
  тестовые данные в `db/seed.sql`.
- **D03 — Аутентификация и RBAC** ✅ — регистрация/вход/выход/профиль,
хэширование паролей, сессии на `signed cookie`, декораторы
`login_required / role_required / admin_required / manager_required`,
админский `blueprint /admin` (демонстрация RBAC), PyTest-тесты.

Следующие модули добавят API (D04), Канбан-доску (D05), загрузку файлов (D06),
ИИ-ассистента (D07), аналитику (D08) и сборку в .exe

## История изменений (Changelog)

Журнал ведётся по модулям — дополняет историю коммитов Git и позволяет
отслеживать версию проекта.

### D03 — Аутентификация и RBAC

- Реализованы маршруты `POST /auth/register`, `POST /auth/login`,
  `POST /auth/logout`, `GET /auth/me`. GET-варианты `/auth/login`
  и `/auth/register` отдают HTML-формы из `templates/auth/`.
- Пароли хранятся только как хэши werkzeug; `User.to_dict()` не выдаёт
  `password_hash` в JSON.
- Настроены сессии: signed cookie (`SECRET_KEY`), `HttpOnly`, `SameSite=Lax`,
  `PERMANENT_SESSION_LIFETIME = 7 дней`; при логине сессия пересоздаётся
  (защита от session fixation).
- Декораторы `login_required`, `role_required(*roles)`, `admin_required`,
  `manager_required` в `backend/decorators.py`. `g.user` заполняется
  в `before_request` внутри `create_app()`.
- Blueprint `/admin` (`backend/admin.py`) — список/создание/удаление/смена
  роли пользователей и `/admin/stats`, всё под `@admin_required`.
- Публичная регистрация создаёт только `worker`; назначение `admin/manager` —
  через админские endpoints.
- Тесты: `tests/conftest.py` (фикстуры `app`, `client`, seed-пользователи)
  и `tests/test_auth.py` (логин/логаут, cookie, 401/403/200 по ролям,
  смена роли, запрет удаления себя).
- Коммит: `feat: auth and RBAC (Role-Based Access Control)`.

### D02 — Проектирование БД и ER-диаграмма

- Спроектирована архитектура данных: 4 сущности (User, Project, Task, Comment)
  и ассоциативная таблица `project_members`.
- Описаны связи: один-ко-многим (User→Project, User→Task×2, Project→Task,
  Task→Comment, User→Comment) и многие-ко-многим (Project↔User — участники).
- Модели реализованы в SQLAlchemy (`backend/models.py`): enum-типы для
  `Role`, `TaskStatus`, `TaskPriority`; хэширование паролей через werkzeug
  (`set_password` / `check_password`); каскадное удаление задач и комментариев.
- ER-диаграмма добавлена как Mermaid-исходник (`docs/ER-diagram.md`) —
  рендерится на GitHub без отдельной картинки.
- Тестовые данные оформлены как статический SQL-файл `db/seed.sql`
  (одноразовая загрузка через `sqlite3 instance/crm.db < db/seed.sql`):
  1 админ, 2 менеджера, 3 исполнителя, 2 проекта, 6 задач, 3 комментария,
  6 связей M:N; пароли сохранены хэшами werkzeug.
- Таблицы создаются автоматически при первом запуске приложения в режиме
  разработки (`db.create_all()` в `create_app`, идемпотентно — данные не
  удаляются; в production схема применяется миграциями).
- Коммит: `feat: database schema and seeders`.

### D01 — Настройка окружения и архитектура

- Создано виртуальное окружение `venv`, зависимости зафиксированы в
  `requirements.txt` (Flask, Flask-SQLAlchemy, SQLAlchemy, Werkzeug, pytest).
- Заложена модульная структура: `backend/` (фабрика `create_app`, `config.py`,
  `models.py`-заглушка), `templates/`, `static/css|js/`, `tests/`, `instance/`.
- Настроен `.gitignore` (venv, `__pycache__`, `instance/`, `.env`, сборки).
- Минимальный Flask-сервер `run.py` с приветственной страницей на
  `http://127.0.0.1:5000`.
- Коммит: `init: project setup`.
