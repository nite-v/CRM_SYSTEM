/* Админ-панель: загрузка статистики и пользователей + CRUD (модуль D05 M2).
 *
 * Загружает /admin/stats и /admin/users через Fetch API, строит таблицу
 * пользователей с инлайн-сменой роли (PATCH) и удалением (DELETE).
 * Форма создания пользователя отправляет POST /admin/users.
 */
(function () {
    'use strict';

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    function init() {
        var btn = document.getElementById('btn-create-user');
        if (btn) btn.addEventListener('click', toggleCreateForm);

        var form = document.getElementById('create-user-form');
        if (form) form.addEventListener('submit', onCreateUser);

        Promise.all([loadStats(), loadUsers()]);
    }

    async function loadStats() {
        try {
            var res = await apiFetch('/admin/stats', { headers: { 'Accept': 'application/json' } });
            if (res.status === 401) {
                window.location.href = '/auth/login?next=/admin/panel';
                return;
            }
            if (res.status === 403) {
                showPanelError('Недостаточно прав: панель доступна только администраторам.');
                return;
            }
            if (!res.ok) throw new Error('HTTP ' + res.status);
            var data = await res.json();
            Object.keys(data).forEach(function (k) {
                var el = document.querySelector('[data-stat="' + k + '"]');
                if (el) el.textContent = data[k];
            });
        } catch (e) {
            showPanelError('Не удалось загрузить статистику: ' + e.message);
        }
    }

    async function loadUsers() {
        var tbody = document.getElementById('users-tbody');
        try {
            var res = await apiFetch('/admin/users', { headers: { 'Accept': 'application/json' } });
            if (res.status === 403) {
                showPanelError('Недостаточно прав.');
                return;
            }
            if (!res.ok) throw new Error('HTTP ' + res.status);
            var data = await res.json();
            tbody.innerHTML = '';
            (data.users || []).forEach(function (u) { tbody.appendChild(makeRow(u)); });
            if (!data.users || data.users.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6" class="empty-hint">Пользователей нет</td></tr>';
            }
        } catch (e) {
            tbody.innerHTML = '<tr><td colspan="6" class="empty-hint">Ошибка загрузки</td></tr>';
        }
    }

    function makeRow(u) {
        var tr = document.createElement('tr');
        var created = u.created_at ? String(u.created_at).slice(0, 10) : '—';
        tr.innerHTML =
            '<td>' + u.id + '</td>' +
            '<td>' + escapeHtml(u.username) + '</td>' +
            '<td>' + escapeHtml(u.email) + '</td>' +
            '<td><select class="input role-select" data-id="' + u.id + '">' +
                roleOptions(u.role) + '</select></td>' +
            '<td>' + created + '</td>' +
            '<td><button class="btn btn-ghost btn-sm btn-delete" data-id="' + u.id + '">Удалить</button></td>';
        var sel = tr.querySelector('.role-select');
        sel.addEventListener('change', function () { changeRole(u.id, sel.value); });
        tr.querySelector('.btn-delete').addEventListener('click', function () { deleteUser(u.id, u.username); });
        return tr;
    }

    function roleOptions(current) {
        return ['admin', 'manager', 'worker'].map(function (r) {
            return '<option value="' + r + '"' + (r === current ? ' selected' : '') + '>' + r + '</option>';
        }).join('');
    }

    async function changeRole(id, role) {
        try {
            var res = await apiFetch('/admin/users/' + id + '/role', {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ role: role })
            });
            if (!res.ok) {
                var d = await res.json().catch(function () { return {}; });
                throw new Error(d.error || 'HTTP ' + res.status);
            }
            toast('Роль обновлена', 'ok');
        } catch (e) {
            toast('Не удалось сменить роль: ' + e.message, 'err');
            loadUsers(); // откатываем select к реальному значению с сервера
        }
    }

    async function deleteUser(id, username) {
        if (!confirm('Удалить пользователя «' + username + '»?')) return;
        try {
            var res = await apiFetch('/admin/users/' + id, { method: 'DELETE' });
            if (!res.ok) {
                var d = await res.json().catch(function () { return {}; });
                throw new Error(d.error || 'HTTP ' + res.status);
            }
            toast('Пользователь удалён', 'ok');
            await Promise.all([loadStats(), loadUsers()]);
        } catch (e) {
            toast('Не удалось удалить: ' + e.message, 'err');
        }
    }

    function toggleCreateForm() {
        var card = document.getElementById('create-user-form-card');
        if (card) card.classList.toggle('hidden');
    }

    async function onCreateUser(e) {
        e.preventDefault();
        var form = e.target;
        var msg = form.querySelector('.msg');
        var payload = {
            username: form.username.value.trim(),
            email: form.email.value.trim().toLowerCase(),
            password: form.password.value,
            role: form.role.value
        };
        msg.className = 'msg';
        msg.textContent = '';
        try {
            var res = await apiFetch('/admin/users', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            var data = await res.json().catch(function () { return {}; });
            if (!res.ok) {
                throw new Error(data.errors
                    ? Object.values(data.errors).join('; ')
                    : (data.error || 'HTTP ' + res.status));
            }
            msg.classList.add('ok');
            msg.textContent = 'Создан: ' + data.user.username;
            form.reset();
            await Promise.all([loadStats(), loadUsers()]);
        } catch (err) {
            msg.classList.add('err');
            msg.textContent = err.message;
        }
    }

    function showPanelError(text) {
        var tbody = document.getElementById('users-tbody');
        if (tbody) tbody.innerHTML =
            '<tr><td colspan="6" class="empty-hint">' + escapeHtml(text) + '</td></tr>';
    }

    function escapeHtml(s) {
        if (s == null) return '';
        return String(s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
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
})();
