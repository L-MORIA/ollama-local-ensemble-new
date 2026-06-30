#!/usr/bin/env python
"""OLLAMA LOCAL ENSEMBLE — 4 workers + 1 arbiter-synthesizer (qwen3.5:122b)"""
import json, subprocess, sys, time, os

OLLAMA = "http://localhost:11434/api/chat"

WORKERS = [
    ("W1", "ornith:35b", "Ornith 35B"),
    ("W2", "north-mini-code-1.0:latest", "North Mini Code 1.0"),
    ("W5", "nemotron-3-nano:latest", "Nemotron 3 Nano"),
    ("W6", "qwen3.6:latest", "Qwen3.6"),
]
ARBITER = "qwen3.5:122b"

TASK = sys.argv[1] if len(sys.argv) > 1 else input("Введите задачу: ")

ARBITER_PROMPT = """Ты — арбитр-синтезатор кода. Твоя задача — проанализировать, оценить и улучшить код.

### ЗАДАЧА
{task}

### РЕШЕНИЯ
{solutions}

### ШАГ 1: АНАЛИЗ И ОЦЕНКА
Для каждого решения напиши:

**Модель: [название]**
- Корректность: X/10
- Читаемость: X/10
- Производительность: X/10
- Структура: X/10
- Достоинства: (что сделано хорошо)
- Недостатки: (что можно улучшить, какие ошибки)

### ШАГ 2: СИНТЕЗ
Создай ИТОГОВУЮ УЛУЧШЕННУЮ ВЕРСИЮ кода:
- Возьми лучшие решения из каждого варианта
- Исправь все найденные ошибки
- Напиши ПОЛНЫЙ РАБОЧИЙ КОД. Без обрывов. С type hints и docstrings.

### ШАГ 3: ПРОВЕРКА
После кода напиши:
**Проверка на ошибки:**
- Какие ошибки были найдены в исходных решениях
- Какие из них исправлены в итоговой версии
- Какие потенциальные проблемы проверены

### ФОРМАТ ОТВЕТА
=== ОЦЕНКИ ===
...
=== ИТОГОВЫЙ КОД ===
```python
...
```
=== ПРОВЕРКА ===
..."""

def qoll(m, t, timeout=1800):
    p = json.dumps({"model":m,"messages":[{"role":"user","content":t}],"stream":False,"options":{"temperature":0.3}})
    with open(r"C:\tmp\oe_qoll.json", "w") as f:
        f.write(p)
    r = subprocess.run(['curl','-s','--max-time',str(timeout),'-X','POST','-H','Content-Type: application/json; charset=utf-8',
        '--data-binary',r'@C:\tmp\oe_qoll.json', OLLAMA], capture_output=True, text=True, timeout=timeout+10)
    try:
        d = json.loads(r.stdout)
        return d.get('message',{}).get('content','')
    except:
        return ""

print("="*60)
print("  OLLAMA LOCAL ENSEMBLE")
print("="*60)
print(f"Задача: {TASK[:80]}...\n")

# ===== РАБОЧИЕ =====
results = {}
for wid, mname, mlabel in WORKERS:
    print(f"[{wid}] {mlabel}... ", end="", flush=True)
    t0 = time.time()
    code = qoll(mname, TASK)
    t = time.time() - t0
    results[wid] = (mlabel, len(code), code)
    print(f"{t:.1f}s ({len(code)} chars)")

# ===== АРБИТР-СИНТЕЗАТОР =====
solutions_text = ""
for wid in results:
    if results[wid][1] > 100:
        solutions_text += f"\n--- {results[wid][0]} ---\n{results[wid][2][:5000]}\n"

prompt = ARBITER_PROMPT.format(task=TASK, solutions=solutions_text)

print(f"\n[{ARBITER}] Анализ, оценка и синтез... ", end="", flush=True)
t0 = time.time()
verdict = qoll(ARBITER, prompt, timeout=1800)
print(f"{time.time()-t0:.1f}s")

print("\n" + "="*60)
print("  RESULTS")
print("="*60)
for wid in ["W1","W2","W5","W6"]:
    if wid in results:
        print(f"  {wid}: {results[wid][0]} — {results[wid][1]} chars")

print(f"\nВердикт от {ARBITER}:")
print(verdict)

# Сохраняем вердикт
run_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "test_results")
os.makedirs(run_dir, exist_ok=True)
with open(os.path.join(run_dir, "ARBITER_VERDICT.txt"), "w", encoding="utf-8") as f:
    f.write(verdict)
print(f"\nВердикт сохранён: {run_dir}/ARBITER_VERDICT.txt")
