#!/usr/bin/env python
"""Арбитр qwen3.5:122b — оценка 6 решений + полные метрики"""
import json, subprocess, time, glob, os

base = "F:/OLLAMA-LOCAL-ENSEMBLE/test_results"
ARBITER = "qwen3.5:122b"
LABEL = "ARBITER_qwen3.5-122b"

# Читаем коды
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

def test_model(m, msg):
    payload_json = {"model": m, "messages": [{"role": "user", "content": msg}],
               "stream": True, "options": {"temperature": 0.2}}
    with open("C:\\tmp\\arb_payload.json", "w") as f: json.dump(payload_json, f)

    t0 = time.time()
    r = subprocess.run(["curl", "--max-time", "1800", "-X", "POST",
        "-H", "Content-Type: application/json; charset=utf-8",
        "--data-binary", "@C:\\tmp\\arb_payload.json",
        "http://localhost:11434/api/chat"],
        capture_output=True, text=False, timeout=1800)
    total = time.time() - t0

    full, mdata = "", {}
    for line in r.stdout.decode("utf-8", errors="ignore").split("\n"):
        if not line.strip(): continue
        try:
            d = json.loads(line); c = d.get("message", {}).get("content", "")
            if c: full += c
            if d.get("done", False): mdata = d
        except: pass

    ls = mdata.get("load_duration", 0) / 1e9
    pe_s = mdata.get("prompt_eval_duration", 0) / 1e9
    e_s = mdata.get("eval_duration", 0) / 1e9
    ec = mdata.get("eval_count", 0)
    pc = mdata.get("prompt_eval_count", 0)
    tok_s = ec / e_s if e_s > 0 else 0
    ptok_s = pc / pe_s if pe_s > 0 else 0

    print(f"{m}: cold={ls:.1f}s prefix={ptok_s:.1f}tok/s gen={tok_s:.1f}tok/s chars={len(full)} total={total:.1f}s")
    return {"code": full, "chars": len(full), "cold_start": round(ls,1), "prefix_tok_s": round(ptok_s,1),
            "gen_tok_s": round(tok_s,1), "eval": ec, "prompt": pc, "total": round(total,1)}

# Выгружаем всё
print("Выгружаю все модели...")
for m in [ARBITER, "qwen3.6:latest", "mistral:7b", "north-mini-code-1.0:latest", "deepseek-r1:8b", "nemotron-3-nano:latest"]:
    p = json.dumps({"model": m, "keep_alive": 0}).encode()
    subprocess.run(["curl", "-s", "-X", "POST", "-H", "Content-Type: application/json",
        "--data-binary", "-", "http://localhost:11434/api/generate"],
        input=p, capture_output=True, timeout=15)
print("Готово\n")

print(f"=== {LABEL} ===")
print(f"\n1-й запрос (холодный старт, промпт {len(prompt)} chars)...")
r1 = test_model(ARBITER, prompt)

print(f"\n2-й запрос (горячий старт)...")
r2 = test_model(ARBITER, prompt)

print(f"\n=== ИТОГ {LABEL} ===")
print(f"Холодный старт: {r1['cold_start']}s | Префилл: {r1['prefix_tok_s']} tok/s | Ген: {r1['gen_tok_s']} tok/s")
print(f"Горячий старт:  {r2['cold_start']}s | Префилл: {r2['prefix_tok_s']} tok/s | Ген: {r2['gen_tok_s']} tok/s")

# Сохраняем
results = {"model": ARBITER, "label": LABEL,
    "cold_start": r1["cold_start"], "hot_start": r2["cold_start"],
    "prefix_tok_s_cold": r1["prefix_tok_s"], "prefix_tok_s_hot": r2["prefix_tok_s"],
    "gen_tok_s_cold": r1["gen_tok_s"], "gen_tok_s_hot": r2["gen_tok_s"],
    "chars_cold": r1["chars"], "chars_hot": r2["chars"],
    "eval_cold": r1["eval"], "eval_hot": r2["eval"],
    "total_time_cold": r1["total"], "total_time_hot": r2["total"]}
with open(f"{base}/{LABEL}_metrics.json", "w") as f: json.dump(results, f, indent=2)
with open(f"{base}/{LABEL}_verdict.txt", "w", encoding="utf-8") as f: f.write(r1["code"])
print(f"\nВердикт и метрики сохранены: {base}/")

# Показываем вердикт
print(f"\n=== ВЕРДИКТ {ARBITER} ===")
print(r1["code"][:4000])
