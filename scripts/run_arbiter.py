#!/usr/bin/env python
"""Арбитр qwen3.6 — оценка 6 решений"""
import json, urllib.request, time, sys, glob, os

base = "F:/OLLAMA-LOCAL-ENSEMBLE/test_results"
solutions = []
label_map = {
    "W1_deepseek-coder-33b": "W1 DeepSeek Coder 33B",
    "W2_north-mini-code": "W2 North Mini Code 1.0",
    "W3_deepseek-r1-8b": "W3 DeepSeek R1 8B",
    "W4_mistral-7b": "W4 Mistral 7B",
    "W5_nemotron-3-nano": "W5 Nemotron 3 Nano",
    "W6_qwen3.6": "W6 Qwen3.6",
}
for f in sorted(glob.glob(f"{base}/W[1-6]*.py")):
    with open(f) as fp: code = fp.read()
    fname = os.path.basename(f).replace(".py", "")
    label = label_map.get(fname, fname)
    solutions.append((label, code))

TASK = "Напиши класс AsyncCSVParser, который асинхронно читает CSV-файл, валидирует строки по схеме (типы колонок), возвращает список словарей. Обработай ошибки: неправильный тип, пустые строки, кодировка. Добавь type hints."

prompt = f"""Ты — экспертный арбитр качества Python кода.

Задача: {TASK}

Ниже представлены 6 решений этой задачи от разных моделей. Оцени каждое решение по 4 критериям (1-10):

1. КОРРЕКТНОСТЬ (1-10): работает ли код? Есть ли ошибки? Обрабатывает ли краевые случаи?
2. ЧИТАЕМОСТЬ (1-10): понятный ли код? Есть ли комментарии, docstrings? Хорошие ли названия?
3. ПРОИЗВОДИТЕЛЬНОСТЬ (1-10): оптимальные ли алгоритмы? Асинхронность? Эффективность?
4. СТРУКТУРА (1-10): правильная ли архитектура? Модульность? Разделение ответственности?

Формат ответа (строго):
```
=== W1: DeepSeek Coder 33B ===
Корректность: X/10
Читаемость: X/10
Производительность: X/10
Структура: X/10
Сильные стороны: ...
Слабые стороны: ...

... (так для всех 6) ...

=== ВЕРДИКТ ===
Лучшее решение: WX
Обоснование: ...
Рейтинг: W1 → W2 → W3 → W4 → W5 → W6 (от лучшего к худшему)
```

Решения:

"""
for label, code in solutions:
    prompt += f"\n--- {label} ---\n{code[:2000]}\n"

# Отправка через Ollama
payload = json.dumps({"model": "qwen3.6:latest",
    "messages": [{"role": "user", "content": prompt}],
    "stream": True, "options": {"temperature": 0.2}}).encode()

with open("C:\\tmp\\arb_payload.json", "w") as f:
    json.dump(json.loads(payload), f)

import subprocess
t0 = time.time()
r = subprocess.run(["curl", "--max-time", "1200", "-X", "POST",
    "-H", "Content-Type: application/json; charset=utf-8",
    "--data-binary", "@C:\\tmp\\arb_payload.json",
    "http://localhost:11434/api/chat"],
    capture_output=True, text=False, timeout=1200)
total = time.time() - t0

full = ""
for line in r.stdout.decode("utf-8", errors="ignore").split("\n"):
    if not line.strip(): continue
    try:
        d = json.loads(line); c = d.get("message", {}).get("content", "")
        if c: full += c
    except: pass

print(f"Арбитр qwen3.6: {total:.1f}s, {len(full)} chars")
print(full[:5000])
# Сохраняем вердикт
with open(f"{base}/ARBITER_VERDICT.txt", "w", encoding="utf-8") as f:
    f.write(full)
print(f"\nВердикт сохранён: {base}/ARBITER_VERDICT.txt")
