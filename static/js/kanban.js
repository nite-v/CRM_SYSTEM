/* Канбан-доска: загрузка задач и drag-and-drop (модуль D05 M2).
 *
 * При загрузке страницы — fetch('/api/tasks') и отрисовка карточек в колонках.
 * Перетаскивание карточки между колонками отправляет PUT /api/tasks/<id>
 * с новым статусом. Если сервер вернул ошибку — карточка возвращается
 * на прежнее место (оптимистичное перемещение с откатом).
 */
(function () {
    'use strict';

    var STATUSES = ['todo', 'in_progress', 'done'];
    var PRIORITY_LABELS = { high: 'Высокий', medium: 'Средний', low: 'Низкий' };
    var STATUS_LABELS = { todo: 'Todo', in_progress: 'In Progress', done: 'Done' };

    var board = document.getElementById('board');
    if (!board) return; // скрипт подключён только на дашборде

    var columns = {};
    STATUSES.forEach(function (s) {
        columns[s] = board.querySelector('.column[data-status="' + s + '"]');
    });

    var drag = { id: null, from: null, card: null };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    function init() {
        STATUSES.forEach(function (s) {
            var list = columns[s].querySelector('.task-list');
            list.addEventListener('dragover', onDragOver);
            list.addEventListener('dragleave', onDragLeave);
            list.addEventListener('drop', onDrop);
        });
        loadTasks();
    }

    async function loadTasks() {
        try {
            var res = await apiFetch('/api/tasks', { headers: { 'Accept': 'application/json' } });
            if (res.status === 401) {
                window.location.href = '/auth/login?next=/dashboard';
                return;
            }
            if (!res.ok) throw new Error('HTTP ' + res.status);
            var data = await res.json();
            render(data.tasks || []);
        } catch (e) {
            toast('Не удалось загрузить задачи: ' + e.message, 'err');
        }
    }

    function render(tasks) {
        STATUSES.forEach(function (s) {
            columns[s].querySelector('.task-list').innerHTML = '';
        });
        tasks.forEach(function (t) {
            var col = columns[t.status] || columns['todo'];
            col.querySelector('.task-list').appendChild(makeCard(t));
        });
        STATUSES.forEach(refreshColumn);
    }

    function makeCard(task) {
        var card = document.createElement('article');
        card.className = 'task-card';
        card.draggable = true;
        card.dataset.id = task.id;
        card.dataset.status = task.status;
        card.addEventListener('dragstart', onDragStart);
        card.addEventListener('dragend', onDragEnd);

        var meta = [];
        if (task.project_name) meta.push(escapeHtml(task.project_name));
        if (task.assignee) meta.push(escapeHtml(task.assignee));
        if (task.deadline) meta.push('до ' + escapeHtml(String(task.deadline).slice(0, 10)));

        card.innerHTML =
            '<p class="task-title">' + escapeHtml(task.title) + '</p>' +
            '<div class="task-meta">' +
                '<span class="pill ' + (task.priority || 'medium') + '">' +
                    (PRIORITY_LABELS[task.priority] || task.priority || '') + '</span>' +
                (meta.length ? '<span>' + meta.join(' &middot; ') + '</span>' : '') +
            '</div>';
        return card;
    }

    function onDragStart(e) {
        drag.id = this.dataset.id;
        drag.from = this.dataset.status;
        drag.card = this;
        this.classList.add('dragging');
        e.dataTransfer.effectAllowed = 'move';
        try { e.dataTransfer.setData('text/plain', this.dataset.id); } catch (_) {}
    }

    function onDragEnd() {
        this.classList.remove('dragging');
        clearDragOver();
        drag = { id: null, from: null, card: null };
    }

    function onDragOver(e) {
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        this.closest('.column').classList.add('drag-over');
    }

    function onDragLeave() {
        this.closest('.column').classList.remove('drag-over');
    }

    async function onDrop(e) {
        e.preventDefault();
        var targetColumn = this.closest('.column');
        var toStatus = targetColumn.dataset.status;
        clearDragOver();
        if (!drag.card) return;
        if (toStatus === drag.from) return; // в ту же колонку

        // Захватываем локально до await: dragend сбросит drag{} ещё до ответа сервера.
        var card = drag.card;
        var fromStatus = drag.from;
        var originalList = columns[fromStatus].querySelector('.task-list');

        // Оптимистично перемещаем карточку в целевую колонку.
        this.appendChild(card);
        refreshColumn(fromStatus);
        refreshColumn(toStatus);

        // Сохраняем статус на сервере.
        try {
            var res = await apiFetch('/api/tasks/' + drag.id, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ status: toStatus })
            });
            if (!res.ok) {
                var data = await res.json().catch(function () { return {}; });
                throw new Error(data.message || data.error || ('HTTP ' + res.status));
            }
            card.dataset.status = toStatus; // сервер подтвердил новый статус
            // Пользователь видит ответ мгновенно: тост-уведомление о смене статуса.
            var titleEl = card.querySelector('.task-title');
            toast('🔔 «' + trunc(titleEl ? titleEl.textContent : 'задача', 30)
                  + '» → ' + (STATUS_LABELS[toStatus] || toStatus), 'ok');
        } catch (err) {
            // Откат: возвращаем карточку на прежнее место.
            originalList.appendChild(card);
            card.dataset.status = fromStatus;
            refreshColumn(fromStatus);
            refreshColumn(toStatus);
            toast('Не удалось сохранить статус: ' + err.message, 'err');
        }
    }

    function refreshColumn(status) {
        var list = columns[status].querySelector('.task-list');
        var cards = list.querySelectorAll('.task-card');
        list.querySelectorAll('.empty-hint').forEach(function (h) { h.remove(); });
        if (cards.length === 0) {
            var hint = document.createElement('p');
            hint.className = 'empty-hint';
            hint.textContent = 'Задач нет';
            list.appendChild(hint);
        }
        columns[status].querySelector('.count').textContent = cards.length;
    }

    function clearDragOver() {
        board.querySelectorAll('.column.drag-over').forEach(function (c) {
            c.classList.remove('drag-over');
        });
    }

    function escapeHtml(s) {
        if (s == null) return '';
        return String(s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    function trunc(s, n) {
        s = String(s || '');
        return s.length > n ? s.slice(0, n) + '…' : s;
    }

    function toast(msg, kind) {
        var t = document.querySelector('.toast');
        if (!t) {
            t = document.createElement('div');
            t.className = 'toast';
            document.body.appendChild(t);
        }
        t.textContent = msg;
        t.className = 'toast ' + (kind || '');
        t.classList.add('show');
        clearTimeout(t._timer);
        t._timer = setTimeout(function () { t.classList.remove('show'); }, 3500);
    }

    // Публичный API для других модулей (task_form.js): перерисовать доску.
    window.TaskBoard = { reload: loadTasks };
})();
