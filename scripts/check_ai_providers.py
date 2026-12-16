#!/usr/bin/env python3
"""Быстрая проверка доступности LLM-провайдеров (D05 M4).

Запуск из корня проекта:
    python scripts/check_ai_providers.py

Без аргументов проверяет все провайдеры по цепочке и показывает,
какой из них реально отвечает прямо сейчас — удобно для диагностики
«почему ИИ не работает» перед демо.

Поддерживает .env в корне проекта (если есть python-dotenv — иначе
читает переменные окружения как есть).
"""
import os
import sys
import time

# Чтобы скрипт работал из корня проекта.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def check_deepseek():
    key = os.environ.get('DEEPSEEK_API_KEY')
    if not key:
        return 'SKIP', 'DEEPSEEK_API_KEY не задан'
    import requests
    t0 = time.time()
    try:
        r = requests.post(
            'https://api.deepseek.com/v1/chat/completions',
            headers={'Authorization': 'Bearer ' + key,
                     'Content-Type': 'application/json'},
            json={'model': os.environ.get('DEEPSEEK_MODEL', 'deepseek-chat'),
                  'messages': [{'role': 'user',
                                'content': 'Скажи одну короткую фразу.'}],
                  'max_tokens': 32, 'temperature': 0.3},
            timeout=25,
        )
        dt = time.time() - t0
        if r.status_code != 200:
            return 'FAIL', 'HTTP %d за %.1fs: %s' % (
                r.status_code, dt, r.text[:120])
        text = r.json()['choices'][0]['message']['content'].strip()
        model = r.json().get('model', '?')
        return 'OK', 'модель=%s за %.1fs: %s' % (model, dt, text[:80])
    except Exception as e:
        return 'FAIL', str(e)[:120]


def check_openrouter():
    key = os.environ.get('OPENROUTER_API_KEY')
    if not key:
        return 'SKIP', 'OPENROUTER_API_KEY не задан'
    import requests
    t0 = time.time()
    model = os.environ.get('OPENROUTER_MODEL', 'z-ai/glm-5.3:free')
    try:
        r = requests.post(
            'https://openrouter.ai/api/v1/chat/completions',
            headers={'Authorization': 'Bearer ' + key,
                     'Content-Type': 'application/json',
                     'HTTP-Referer': 'https://github.com/nite-v/CRM_SYSTEM',
                     'X-Title': 'CRM System check'},
            json={'model': model,
                  'messages': [{'role': 'user',
                                'content': 'Скажи одну короткую фразу.'}],
                  'max_tokens': 32, 'temperature': 0.3},
            timeout=25,
        )
        dt = time.time() - t0
        if r.status_code != 200:
            return 'FAIL', 'HTTP %d за %.1fs: %s' % (
                r.status_code, dt, r.text[:120])
        text = r.json()['choices'][0]['message']['content'].strip()
        used = r.json().get('model', model)
        return 'OK', 'модель=%s за %.1fs: %s' % (used, dt, text[:80])
    except Exception as e:
        return 'FAIL', str(e)[:120]


def check_llmf():
    try:
        import llmf
    except ImportError:
        return 'SKIP', 'библиотека llmf не установлена (pip install llmf)'
    llmf.configure(model='best', max_tokens=32, timeout=8, deadline=20,
                   max_attempts=4, routing='adaptive')
    t0 = time.time()
    try:
        reply = llmf.chat('Скажи одну короткую фразу по-русски.')
        dt = time.time() - t0
        text = str(reply).strip()
        return 'OK', 'провайдер=%s модель=%s за %.1fs: %s' % (
            getattr(reply, 'provider', '?'),
            getattr(reply, 'model', '?'), dt, text[:80])
    except Exception as e:
        return 'FAIL', str(e)[:200]


def main():
    print('=== Проверка LLM-провайдеров (D05 M4) ===\n')
    print('Режим: LLM_PROVIDER =', os.environ.get('LLM_PROVIDER', 'auto'))
    print()

    for name, fn in [('DeepSeek', check_deepseek),
                     ('OpenRouter', check_openrouter),
                     ('llmf (keyless)', check_llmf)]:
        status, detail = fn()
        marker = {'OK': '[ OK ]', 'FAIL': '[FAIL]', 'SKIP': '[SKIP]'}[status]
        print('  %-18s %s  %s' % (name, marker, detail))

    print()
    print('Подсказка: если DeepSeek/OpenRouter SKIP — задайте API-ключ в .env')
    print('  DEEPSEEK_API_KEY=...      (https://platform.deepseek.com/api_keys)')
    print('  OPENROUTER_API_KEY=...    (https://openrouter.ai/keys, free-модели $0)')


if __name__ == '__main__':
    main()
