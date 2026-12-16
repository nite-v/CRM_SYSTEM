#!/usr/bin/env python3
"""Диагностика сети и LLM-провайдеров (D05 M4).

Запуск из корня проекта:
    python scripts/diagnose_ai.py

Проверяет по шагам, почему ИИ-модуль не работает:
  1. Прокси-переменные окружения (могут перехватывать трафик)
  2. DNS-разрешение хостов LLM-эндпоинтов
  3. Прямые HTTPS-запросы к api.deepseek.com, openrouter.ai, pollinations.ai
  4. SSL-сертификаты (частая проблема на Linux)
  5. llmf: какие провайдеры живы (health check)
  6. Реальный вызов LMF().chat.completions.create()

Вывод показывает, что именно заблокировано — так понятно, чинить ли
DNS/firewall/прокси, или просто задать DEEPSEEK_API_KEY.
"""
import os
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

GREEN = '\033[32m'
RED = '\033[31m'
YELLOW = '\033[33m'
CYAN = '\033[36m'
RESET = '\033[0m'


def ok(msg):
    print(f'  {GREEN}[ OK ]{RESET} {msg}')

def fail(msg):
    print(f'  {RED}[FAIL]{RESET} {msg}')

def warn(msg):
    print(f'  {YELLOW}[WARN]{RESET} {msg}')

def info(msg):
    print(f'  {CYAN}[INFO]{RESET} {msg}')


def section(title):
    print(f'\n{CYAN}=== {title} ==={RESET}')


def test_dns(host):
    """DNS-разрешение хоста."""
    t0 = time.time()
    try:
        ip = socket.gethostbyname(host)
        dt = (time.time() - t0) * 1000
        ok(f'DNS {host:35s} -> {ip}  ({dt:.0f} ms)')
        return True
    except socket.gaierror as e:
        fail(f'DNS {host:35s} -> {e}')
        return False
    except Exception as e:
        fail(f'DNS {host:35s} -> {type(e).__name__}: {e}')
        return False


def test_https(url, label, expect_status=200):
    """Прямой HTTPS-запрос без библиотек (urllib)."""
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) CRM-Diag/1.0',
        })
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=12, context=ctx) as r:
            dt = time.time() - t0
            body = r.read(100)
            ok(f'{label:35s} HTTP {r.status} за {dt:.1f}s ({len(body)} bytes)')
            return True
    except urllib.error.HTTPError as e:
        dt = time.time() - t0
        # HTTP 401/403 без ключа — норма, значит сервер достижим
        if e.code in (401, 403) and expect_status in (401, 403):
            ok(f'{label:35s} HTTP {e.code} за {dt:.1f}s (сервер достижим, ключ не нужен для проверки)')
        else:
            ok(f'{label:35s} HTTP {e.code} за {dt:.1f}s (сервер достижим)')
        return True
    except urllib.error.URLError as e:
        dt = time.time() - t0
        reason = str(e.reason)
        if 'timed out' in reason.lower():
            fail(f'{label:35s} TIMEOUT за {dt:.1f}s (firewall/прокси?)')
        elif 'no address' in reason.lower() or 'name resolution' in reason.lower():
            fail(f'{label:35s} DNS FAIL: {reason}')
        elif 'certificate' in reason.lower() or 'ssl' in reason.lower():
            fail(f'{label:35s} SSL FAIL: {reason[:80]}')
        else:
            fail(f'{label:35s} URLError за {dt:.1f}s: {reason[:80]}')
        return False
    except Exception as e:
        dt = time.time() - t0
        fail(f'{label:35s} {type(e).__name__} за {dt:.1f}s: {str(e)[:80]}')
        return False


def main():
    print(f'{CYAN}═══════════════════════════════════════════════════════════════{RESET}')
    print(f'{CYAN}  Диагностика ИИ-модуля CRM (D05 M4){RESET}')
    print(f'{CYAN}═══════════════════════════════════════════════════════════════{RESET}')

    # --- 1. Прокси-переменные ---
    section('1. Прокси-переменные окружения')
    proxy_vars = ['HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy',
                  'ALL_PROXY', 'NO_PROXY']
    found_proxy = False
    for v in proxy_vars:
        val = os.environ.get(v)
        if val:
            warn(f'{v}={val}')
            found_proxy = True
    if not found_proxy:
        ok('Прокси-переменные не заданы (прямой трафик)')
    else:
        info('Если прокси не ваш — попробуйте: unset HTTP_PROXY HTTPS_PROXY')

    # --- 2. DNS ---
    section('2. DNS-разрешение хостов')
    hosts = [
        'api.deepseek.com',
        'openrouter.ai',
        'text.pollinations.ai',
        'kilo-openrouter',  # может не быть в DNS — это внутренний alias llmf
    ]
    dns_ok = all(test_dns(h) for h in hosts)

    # --- 3. Прямые HTTPS-запросы ---
    section('3. Прямые HTTPS-запросы (urllib, без llmf)')
    urls = [
        ('https://api.deepseek.com/v1/models', 'api.deepseek.com', 401),
        ('https://openrouter.ai/api/v1/models', 'openrouter.ai', 200),
        ('https://text.pollinations.ai/', 'pollinations.ai', 200),
    ]
    https_ok = all(test_https(u, l, e) for u, l, e in urls)

    if not https_ok:
        print()
        warn('HTTPS-запросы не проходят — проблема в сети, не в коде.')
        info('Возможные причины на CachyOS/Linux:')
        info('  • Firewall: sudo firewall-cmd --state или sudo ufw status')
        info('  • DNS: проверьте /etc/resolv.conf, попробуйте 8.8.8.8')
        info('  • Прокси: env | grep -i proxy')
        info('  • SSL-сертификаты: sudo pacman -S ca-certificates')

    # --- 4. SSL ---
    section('4. SSL-сертификаты')
    try:
        ctx = ssl.create_default_context()
        # Проверим, что certifi/системные сертификаты работают
        with urllib.request.urlopen('https://api.deepseek.com/v1/models',
                                    timeout=10, context=ctx) as r:
            ok(f'SSL валиден, сертификат проверен (HTTP {r.status})')
    except urllib.error.HTTPError:
        ok('SSL валиден (сервер достижим, HTTP 401 без ключа — норма)')
    except ssl.SSLError as e:
        fail(f'SSL ошибка: {e}')
        info('Обновите сертификаты: sudo pacman -S ca-certificates')
    except Exception as e:
        fail(f'SSL/сеть: {type(e).__name__}: {str(e)[:80]}')

    # --- 5. llmf: какие провайдеры живы ---
    section('5. llmf: health check провайдеров')
    try:
        from llmf import LLMF
        client = LLMF(timeout=6, deadline=10, max_attempts=3)
        if hasattr(client, 'health'):
            results = client.health()
            if isinstance(results, list):
                for r in results[:10]:
                    status = (GREEN + 'OK' + RESET) if r.ok else (RED + 'DOWN' + RESET)
                    err = f' | {r.error[:60]}' if hasattr(r, 'error') and r.error else ''
                    print(f'  {status:12s} {r.provider:25s} {r.model:40s}{err}')
                alive = sum(1 for r in results if r.ok)
                total = len(results)
                info(f'Живых провайдеров: {alive}/{total}')
            else:
                info(f'health() вернул: {str(results)[:200]}')
        else:
            info('Метод health() недоступен в этой версии llmf')
    except ImportError:
        fail('Библиотека llmf не установлена: pip install llmf')
    except Exception as e:
        fail(f'llmf health: {type(e).__name__}: {str(e)[:100]}')

    # --- 6. Реальный вызов LLMF().chat.completions.create() ---
    section('6. Реальный вызов llmf (LMF().chat.completions.create)')
    try:
        from llmf import LLMF, AllProvidersFailed
        client = LLMF(timeout=8, deadline=15, max_attempts=6)
        t0 = time.time()
        try:
            r = client.chat.completions.create(
                model='best',
                messages=[{'role': 'user',
                           'content': 'Скажи "привет" по-русски, одним словом.'}],
                temperature=0.3,
            )
            dt = time.time() - t0
            text = r.choices[0].message.content.strip()
            ok(f'Ответ за {dt:.1f}s | model={r.model}')
            print(f'  Текст: {text[:80]}')
        except AllProvidersFailed as e:
            dt = time.time() - t0
            fail(f'Все провайдеры llmf упали за {dt:.1f}s')
            errs = getattr(e, 'errors', None) or []
            for er in errs[:5]:
                print(f'    - {str(er)[:100]}')
    except Exception as e:
        fail(f'{type(e).__name__}: {str(e)[:120]}')

    # --- 7. DeepSeek (если есть ключ) ---
    section('7. DeepSeek API (если задан DEEPSEEK_API_KEY)')
    key = os.environ.get('DEEPSEEK_API_KEY')
    if not key:
        info('DEEPSEEK_API_KEY не задан в .env')
        info('Если llmf не работает — зарегистрируйтесь на')
        info('  https://platform.deepseek.com/api_keys')
        info('и вписать ключ в .env: DEEPSEEK_API_KEY=sk-...')
    else:
        info(f'Ключ задан ({key[:8]}...)')
        import json as _json
        import urllib.request as ur
        payload = _json.dumps({
            'model': 'deepseek-chat',
            'messages': [{'role': 'user', 'content': 'привет'}],
            'max_tokens': 16,
        }).encode('utf-8')
        req = ur.Request(
            'https://api.deepseek.com/v1/chat/completions',
            data=payload,
            headers={'Authorization': 'Bearer ' + key,
                     'Content-Type': 'application/json'},
        )
        t0 = time.time()
        try:
            with ur.urlopen(req, timeout=15) as r:
                dt = time.time() - t0
                import json
                data = json.loads(r.read())
                txt = data['choices'][0]['message']['content']
                ok(f'DeepSeek ответил за {dt:.1f}s: {txt[:50]}')
        except Exception as e:
            dt = time.time() - t0
            fail(f'DeepSeek за {dt:.1f}s: {type(e).__name__}: {str(e)[:80]}')

    # --- Итог ---
    section('ИТОГ')
    print(f"""
Если шаг 3 (HTTPS) FAIL — проблема в сети (firewall/DNS/прокси), не в коде.
  → CachyOS: проверьте sudo firewall-cmd --state
  → Попробуйте: sudo pacman -S ca-certificates && sudo pacman -Syu
  → DNS: echo 'nameserver 8.8.8.8' | sudo tee /etc/resolv.conf

Если шаг 3 OK, а шаг 6 (llmf) FAIL — llmf-эндпоинты заблокированы
или rate-limited с вашего IP.
  → Решение: задайте DEEPSEEK_API_KEY в .env (шаг 7)
  → DeepSeek (api.deepseek.com) работает в РФ без VPN, ~$0.27/1M токенов.

Если всё OK, но в браузере модалка висит — перезапустите Flask-сервер
и очистите кэш браузера (Ctrl+Shift+R).
""")


if __name__ == '__main__':
    main()
