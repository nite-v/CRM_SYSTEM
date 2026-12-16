/* ИИ-ассистент: кнопка «Совет от ИИ» + модалка (D05 M4).
 *
 * По клику — POST /api/ai/advice (через apiFetch с JWT-заголовком Bearer),
 * в модалке показывается спиннер, затем ответ LLM (llmf) и мета: провайдер,
 * модель, сколько задач в работе проанализировано. При ошибке — toast.
 */
(function () {
    'use strict';

    var btn = document.getElementById('ai-advice-btn');
    if (!btn) return; // кнопка есть только на дашборде

    var overlay = document.getElementById('ai-modal');
    var spinner = document.getElementById('ai-spinner');
    var adviceEl = document.getElementById('ai-advice');
    var closeBtn = document.getElementById('ai-modal-close');

    btn.addEventListener('click', ask);
    closeBtn.addEventListener('click', closeModal);
    overlay.addEventListener('click', function (e) {
        if (e.target === overlay) closeModal();          // клик по затемнению
    });
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && !overlay.classList.contains('hidden')) closeModal();
    });

    async function ask() {
        openModal();
        setLoading(true);
        // Жёсткий фронтенд-таймаут 30 c: даже если llmf завис на сервере,
        // модалка не останется висеть «вечно» — покажем toast и закроем.
        var ctrl = new AbortController();
        var timer = setTimeout(function () { ctrl.abort(); }, 30000);
        try {
            var res = await apiFetch('/api/ai/advice', {
                method: 'POST',
                headers: { 'Accept': 'application/json' },
                signal: ctrl.signal
            });
            if (res.status === 401) {
                window.location.href = '/auth/login?next=/dashboard';
                return;
            }
            if (!res.ok) throw new Error('HTTP ' + res.status);
            render(await res.json());
        } catch (e) {
            setLoading(false);
            closeModal();
            if (e && e.name === 'AbortError') {
                toast('ИИ не ответил за 30 с — эндпоинты могут быть недоступны. Попробуйте ещё раз.', 'err');
            } else {
                toast('Не удалось получить совет: ' + e.message, 'err');
            }
        } finally {
            clearTimeout(timer);
        }
    }

    function render(data) {
        setLoading(false);
        var meta = [];
        if (data.provider) meta.push('провайдер: ' + esc(data.provider));
        if (data.model)    meta.push('модель: ' + esc(String(data.model)));
        if (typeof data.tasks_analyzed === 'number')
            meta.push('задач в работе: ' + data.tasks_analyzed);
        adviceEl.innerHTML =
            '<p class="ai-text">' + esc(data.advice || '').replace(/\n/g, '<br>') + '</p>' +
            (meta.length ? '<p class="ai-meta">' + meta.join(' &middot; ') + '</p>' : '');
    }

    function openModal() { overlay.classList.remove('hidden'); }
    function closeModal() { overlay.classList.add('hidden'); }
    function setLoading(on) {
        spinner.classList.toggle('hidden', !on);
        adviceEl.classList.toggle('hidden', on);
        if (on) adviceEl.innerHTML = '';
    }

    function esc(s) {
        if (s == null) return '';
        return String(s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    // toast совпадает с kanban.js: один элемент .toast, авто-скрытие.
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
