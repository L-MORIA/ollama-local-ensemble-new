#!/usr/bin/env python
"""Тест всех локальных моделей Ollama для OLLAMA-LOCAL-ENSEMBLE"""
import json, subprocess, sys, time, os

OLLAMA = "http://localhost:11434/api/chat"
OUT_DIR = "F:/OLLAMA-LOCAL-ENSEMBLE"

# 7 рабочих + 2 арбитра
MODELS = [
    ("W1", "deepseek-coder:33b", "DeepSeek Coder 33B"),
    ("W2", "north-mini-code-1.0:latest", "North Mini Code 1.0"),
    ("W3", "deepseek-r1:8b", "DeepSeek R1 8B"),
    ("W4", "qwen3:8b", "Qwen3 8B"),
    ("W5", "mistral:7b", "Mistral 7B"),
    ("W6", "nemotron-3-nano:latest", "Nemotron 3 Nano"),
    ("W7", "qwen3.6:latest", "Qwen3.6"),
    ("A1", "qwen3.5:122b", "Qwen3.5 122B (арбитр)"),
    ("A2", "qwen3.6:latest", "Qwen3.6 (арбитр)"),
]

TASKS = [
    ("simple", "Напиши функцию на Python merge_sort(arr), которая сортирует список чисел слиянием. Добавь временную сложность в docstring."),
    ("medium", "Напиши класс AsyncCSVParser, который асинхронно читает CSV-файл, валидирует строки по переданной схеме (типы колонок), и возвращает список словарей. Обработай ошибки: неправильный тип, пустые строки, кодировка. Добавь type hints."),
    ("hard", "Создай FastAPI-приложение — REST API для управления задачами (Todo). Методы: CRUD, поиск по тексту, пагинация. Хранилище — in-memory с persist в JSON. Добавь async, Pydantic модели, dependency injection, middleware для логирования времени запросов. Код должен быть production-ready с обработкой ошибок."),
]

def query_ollama(model_name, prompt, timeout=1200):
    """Отправить запрос к Ollama и вернуть результат"""
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
        "options": {"temperature": 0.3}
    }
    
    with open("/tmp/oe.json", "w") as f:
        json.dump(payload, f)
    
    t0 = time.time()
    result = subprocess.run(
        ["curl", "--max-time", str(timeout), "-X", "POST",
         "-H", "Content-Type: application/json; charset=utf-8",
         "--data-binary", "@/tmp/oe.json", OLLAMA],
        capture_output=True, text=False, timeout=timeout+10
    )
    total = time.time() - t0
    
    full, metrics = "", {}
    for line in result.stdout.decode("utf-8", errors="ignore").split("\n"):
        if not line.strip():
            continue
        try:
            d = json.loads(line)
            c = d.get("message", {}).get("content", "")
            if c:
                full += c
            if d.get("done", False):
                metrics = d
        except:
            pass
    
    ls = metrics.get("load_duration", 0) / 1e9
    pe_s = metrics.get("prompt_eval_duration", 0) / 1e9
    e_s = metrics.get("eval_duration", 0) / 1e9
    ec = metrics.get("eval_count", 0)
    pc = metrics.get("prompt_eval_count", 0)
    tok_s = ec / e_s if e_s > 0 else 0
    
    return {
        "time": round(total, 1),
        "chars": len(full),
        "code": full,
        "tok_s": round(tok_s, 1),
        "eval_count": ec,
        "eval_duration_s": round(e_s, 1),
        "hot_start_s": round(ls + pe_s, 1),
        "load_s": round(ls, 1),
    }


def rate_solution(code, task_level):
    """Простая оценка качества решения"""
    score = 0
    
    if task_level == "simple":
        if "def merge_sort" in code or "def sort" in code.lower():
            score += 2
        if "O(n" in code.lower() or "O(log" in code.lower():
            score += 1
        if "\"\"\"" in code or "'''" in code:
            score += 1
        if "return" in code:
            score += 1
    
    elif task_level == "medium":
        if "async" in code:
            score += 1
        if "class" in code:
            score += 1
        if "def" in code:
            score += 1
        if "type" in code.lower() or "typing" in code.lower() or ": " in code:
            score += 1
        if "try" in code or "except" in code or "raise" in code:
            score += 1
        if "csv" in code.lower():
            score += 1
    
    elif task_level == "hard":
        if "FastAPI" in code or "fastapi" in code:
            score += 1
        if "async" in code:
            score += 1
        if "class" in code:
            score += 1
        if "pydantic" in code.lower() or "BaseModel" in code:
            score += 1
        if "crud" in code.lower() or "create" in code.lower() or "post" in code.lower():
            score += 1
        if "get" in code.lower() and "put" in code.lower() or "delete" in code.lower():
            score += 1
        if "depends" in code.lower() or "Depends" in code:
            score += 1
        if "middleware" in code.lower() or "middleware" in code:
            score += 1
    
    return min(score, 5)


print("=" * 80)
print("     OLLAMA LOCAL ENSEMBLE — ТЕСТ МОДЕЛЕЙ")
print("=" * 80)

all_results = []

for wid, mname, mlabel in MODELS:
    print(f"\n{'='*60}")
    print(f"  [{wid}] {mlabel} ({mname})")
    print(f"{'='*60}")
    
    # Не выгружаем — keep_in_memory=1 держит модель в RAM
    
    model_data = {"id": wid, "model": mname, "label": mlabel, "tasks": []}
    
    for tid, tprompt in TASKS:
        print(f"    Задача {tid}... ", end="", flush=True)
        
        timeout = 1200 if mname in ("qwen3.5:122b",) else 600
        
        try:
            r = query_ollama(mname, tprompt, timeout)
            score = rate_solution(r["code"], tid)
            
            print(f"{r['time']}s | {r['tok_s']} tok/s | {r['chars']} chars | score={score}/5")
            
            # Сохраняем код в файл
            task_dir = f"{OUT_DIR}/test_results/{wid}_{mlabel.replace(' ', '_')}"
            os.makedirs(task_dir, exist_ok=True)
            with open(f"{task_dir}/{tid}.py", "w", encoding="utf-8") as f:
                f.write(r["code"])
            
            model_data["tasks"].append({
                "task": tid,
                "time": r["time"],
                "tok_s": r["tok_s"],
                "chars": r["chars"],
                "score": score,
                "eval_count": r["eval_count"],
            })
        except Exception as e:
            print(f"ERROR: {e}")
            model_data["tasks"].append({
                "task": tid,
                "time": 999,
                "tok_s": 0,
                "chars": 0,
                "score": 0,
                "error": str(e),
            })
    
    all_results.append(model_data)

# Итоговая таблица
print("\n\n" + "=" * 80)
print("     ИТОГОВАЯ ТАБЛИЦА")
print("=" * 80)

header = f"{'Модель':30s} | {'Задача':8s} | {'Время':8s} | {'tok/s':8s} | {'Chars':7s} | {'Оценка':7s}"
print(header)
print("-" * len(header))

for md in all_results:
    for td in md["tasks"]:
        model_label = md["label"][:28]
        task_label = td["task"][:8]
        time_str = f"{td['time']}s" if td['time'] < 999 else "TIMEOUT"
        tok_str = f"{td['tok_s']}" if td['tok_s'] > 0 else "-"
        score_str = f"{td['score']}/5" if 'score' in td else "-"
        print(f"{model_label:30s} | {task_label:8s} | {time_str:8s} | {tok_str:8s} | {td['chars']:7d} | {score_str:7s}")

# Сводка
print("\n\nСводка по моделям (средняя оценка):")
for md in sorted(all_results, key=lambda x: sum(t.get("score", 0) for t in x["tasks"]), reverse=True):
    scores = [t.get("score", 0) for t in md["tasks"]]
    avg = sum(scores) / len(scores) if scores else 0
    total_time = sum(t.get("time", 0) for t in md["tasks"] if t.get("time", 0) < 900)
    print(f"  {md['label']:30s} | avg score: {avg:.1f}/5 | total time: {total_time:.0f}s")

print("\nРезультаты сохранены в F:/OLLAMA-LOCAL-ENSEMBLE/test_results/")
