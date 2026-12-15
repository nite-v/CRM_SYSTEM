/* Общий JS-слой авторизации (D05 M3): JWT в localStorage + Bearer-заголовок.
 *
 * Auth.getToken/setToken/clearToken — управление access-токеном.
 * apiFetch(url, opts) — fetch с автоматическим прикреплением
 *   `Authorization: Bearer <token>` и обновлением токена при 401 через
 *   POST /auth/refresh (refresh-токен лежит в httpOnly-cookie).
 * При безуспешном refresh — токен очищается и пользователь уходит на /auth/login.
 */
(function () {
    'use strict';

    var TOKEN_KEY = 'access_token';

    window.Auth = {
        getToken: function () { return localStorage.getItem(TOKEN_KEY); },
        setToken: function (t) { localStorage.setItem(TOKEN_KEY, t); },
        clearToken: function () { localStorage.removeItem(TOKEN_KEY); },
        loggedOutRedirect: function () {
            var next = encodeURIComponent(window.location.pathname + window.location.search);
            window.location.href = '/auth/login?next=' + next;
        }
    };

    window.apiFetch = async function (url, opts) {
        opts = opts || {};
        opts.headers = opts.headers || {};
        var tok = Auth.getToken();
        if (tok) opts.headers['Authorization'] = 'Bearer ' + tok;

        var res = await fetch(url, opts);

        if (res.status === 401) {
            // Пробуем обновить access-токен по refresh-cookie.
            var r = await fetch('/auth/refresh', { method: 'POST' });
            var fresh = null;
            if (r.ok) {
                fresh = await r.json().catch(function () { return null; });
            }
            if (fresh && fresh.access_token) {
                Auth.setToken(fresh.access_token);
                opts.headers['Authorization'] = 'Bearer ' + fresh.access_token;
                res = await fetch(url, opts); // повтор исходного запроса
            }
            if (res.status === 401) {
                // Refresh не помог — сессия истекла, выходим на страницу входа.
                Auth.clearToken();
                Auth.loggedOutRedirect();
            }
        }
        return res;
    };

    // Выход: очищаем localStorage перед уходом на /auth/logout (сервер чистит cookie).
    document.addEventListener('DOMContentLoaded', function () {
        document.querySelectorAll('a[href$="/auth/logout"]').forEach(function (a) {
            a.addEventListener('click', function () { Auth.clearToken(); });
        });
    });
})();
