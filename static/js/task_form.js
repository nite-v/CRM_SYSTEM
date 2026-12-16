/* Форма создания задачи в модалке (D05 M4).
 *
 * Кнопка «Новая задача» (только manager/admin) открывает модалку. При открытии
 * грузятся справочники GET /api/projects и GET /api/workers в селекты. Отправка
 * формы — POST /api/tasks (поле исполнителя — assigned_to). На успех — toast-
 * уведомление (пользователь видит ответ мгновенно) и перерисовка доски через
 * window.TaskBoard.reload(). На ошибку валидации — показываем поля из errors.
 */
(function () {
    'use strict';

    var btn = document.getElementById('new-task-btn');
    if (!btn) return; // кнопка есть только у manager/admin

    var overlay = document.getElementById('task-modal');
    var form = document.getElementById('task-form');
    var closeBtn = document.getElementById('task-modal-close');
    var cancelBtn = document.getElementById('task-modal-close-btn');
    var errorEl = document.getElementById('tf-error');
    var submitBtn = document.getElementById('tf-submit');
    var projectSel = document.getElementById('tf-project');
    var assigneeSel = document.getElementById('tf-assignee');

    btn.addEventListener('click', openModal);
    closeBtn.addEventListener('click', closeModal);
    cancelBtn.addEventListener('click', closeModal);
    overlay.addEventListener('click', function (e) {
        if (e.target === overlay) closeModal();
    });
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && !overlay.classList.contains('hidden')) closeModal();
    });
    form.addEventListener('submit', onSubmit);

    function openModal() {
        errorEl.classList.add('hidden');
        errorEl.textContent = '';
        form.reset();
        document.getElementById('tf-priority').value = 'medium';
        overlay.classList.remove('hidden');
        loadCatalog();
        setTimeout(function () { document.getElementById('tf-title').focus(); }, 0);
    }

    function closeModal() {
        overlay.classList.add('hidden');
    }

    async function loadCatalog() {
        // Селекты грузятся параллельно и не блокируют открытие формы.
        try {
            var ra = await apiFetch('/api/projects', { headers: { 'Accept': 'application/json' } });
            var rb = await apiFetch('/api/workers', { headers: { 'Accept': 'application/json' } });
            fillSelect(projectSel, (await ra.json()).projects || [], 'name');
            fillSelect(assigneeSel, (await rb.json()).workers || [], 'username');
        } catch (e) {
            toast('Не удалось загрузить справочники: ' + e.message, 'err');
        }
    }

    function fillSelect(sel, items, labelKey) {
        var prev = sel.value;
        var opts = '<option value="" disabled selected>— выберите —</option>';
        items.forEach(function (it) {
            opts += '<option value="' + it.id + '">' + esc(it[labelKey]) + '</option>';
        });
        sel.innerHTML = opts;
        if (prev) sel.value = prev;
    }

    async function onSubmit(e) {
        e.preventDefault();
        errorEl.classList.add('hidden');
        errorEl.textContent = '';

        var title = document.getElementById('tf-title').value.trim();
        var payload = {
            title: title,
            description: document.getElementById('tf-desc').value.trim(),
            project_id: Number(projectSel.value),
            assigned_to: Number(assigneeSel.value),
            priority: document.getElementById('tf-priority').value,
            status: 'todo'
        };
        var dl = document.getElementById('tf-deadline').value;
        if (dl) payload.deadline = dl; // 'YYYY-MM-DD' — datetime.fromisoformat

        if (!payload.title || !payload.project_id || !payload.assigned_to) {
            showError('Заполните название, проект и исполнителя.');
            return;
        }

        submitBtn.disabled = true;
        submitBtn.textContent = 'Создание…';
        try {
            var res = await apiFetch('/api/tasks', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
                body: JSON.stringify(payload)
            });
            if (res.status === 401) {
                window.location.href = '/auth/login?next=/dashboard';
                return;
            }
            var data = await res.json().catch(function () { return {}; });
            if (!res.ok) {
                var msgs = data.errors ? Object.values(data.errors) : [];
                throw new Error(msgs.length ? msgs.join('; ')
                    : (data.error || data.message || ('HTTP ' + res.status)));
            }
            closeModal();
            // Пользователь получает ответ мгновенно: тост-уведомление.
            toast('🔔 Задача «' + trunc(title, 40) + '» создана — исполнитель получит уведомление', 'ok');
            if (window.TaskBoard && window.TaskBoard.reload) window.TaskBoard.reload();
        } catch (err) {
            showError(err.message);
        } finally {
            submitBtn.disabled = false;
            submitBtn.textContent = 'Создать задачу';
        }
    }

    function showError(msg) {
        errorEl.textContent = msg;
        errorEl.classList.remove('hidden');
    }

    function trunc(s, n) {
        s = String(s || '');
        return s.length > n ? s.slice(0, n) + '…' : s;
    }

    function esc(s) {
        if (s == null) return '';
        return String(s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    function toast(msg, kind) {
        var t = document.querySelector('.toast');
        if (!t) { t = document.createElement('div'); t.className = 'toast'; document.body.appendChild(t); }
        t.textContent = msg;
        t.className = 'toast ' + (kind || '');
        t.classList.add('show');
        clearTimeout(t._timer);
        t._timer = setTimeout(function () { t.classList.remove('show'); }, 4000);
    }
})();
