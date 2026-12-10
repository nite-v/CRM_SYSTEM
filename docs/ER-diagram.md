# ER-диаграмма CRM-системы (модуль D02)

Модель данных спроектирована в модуле D02. ER-диаграмма ниже написана на
**Mermaid** — GitHub рендерит её автоматически при просмотре этого файла
на сайте, отдельная картинка не требуется.

Реализация моделей: [`backend/models.py`](../backend/models.py).

## Сущности

- **User** — пользователь (Admin / Manager / Worker).
- **Project** — проект, создаётся менеджером.
- **Task** — задача в проекте, назначенная исполнителю.
- **Comment** — комментарий к задаче.
- **project_members** — ассоциативная таблица связи M:N между Project и User.

## Связи

| Связь | Тип | Описание |
| --- | --- | --- |
| User → Project (`created_by`) | один-ко-многим | Менеджер создаёт проекты |
| User → Task (`created_by`) | один-ко-многим | Менеджер ставит задачи |
| User → Task (`assigned_to`) | один-ко-многим | Исполнителю назначены задачи |
| Project → Task (`project_id`) | один-ко-многим | Проект содержит задачи |
| Task → Comment (`task_id`) | один-ко-многим | У задачи есть комментарии |
| User → Comment (`author_id`) | один-ко-многим | Пользователь пишет комментарии |
| Project ↔ User (`members`) | **многие-ко-многим** | Участники проекта через `project_members` |

## Диаграмма

```mermaid
erDiagram
    USER ||--o{ PROJECT : creates
    USER ||--o{ TASK : creates
    USER ||--o{ TASK : assigned
    USER ||--o{ COMMENT : writes
    PROJECT ||--o{ TASK : contains
    TASK ||--o{ COMMENT : has
    PROJECT }o--o{ USER : members

    USER {
        int id PK
        string username UK
        string email UK
        string password_hash
        enum role
        datetime created_at
    }
    PROJECT {
        int id PK
        string name
        text description
        int created_by FK
        datetime created_at
    }
    TASK {
        int id PK
        string title
        text description
        enum status
        enum priority
        int project_id FK
        int assigned_to FK
        int created_by FK
        datetime deadline
        datetime created_at
    }
    COMMENT {
        int id PK
        int task_id FK
        int author_id FK
        text content
        datetime created_at
    }
```

## Примечания

- `password_hash` хранит хэш пароля (werkzeug), открытый пароль в БД не хранится.
- `status` задачи принимает значения `todo` / `in_progress` / `done` — основа
  Канбан-доски (Todo → In Progress → Done).
- `priority` (`low` / `medium` / `high`) введён заранее для модуля аналитики.
- Каскадное удаление: при удалении проекта удаляются его задачи, при удалении
  задачи — её комментарии (`cascade="all, delete-orphan"`).
