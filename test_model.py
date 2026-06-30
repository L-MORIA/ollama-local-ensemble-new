#!/usr/bin/env python
"""W1: deepseek-coder:33b — полный цикл теста"""
import json, subprocess, sys, time, os

OLLAMA = "http://localhost:11434/api/chat"
TASK = "Напиши класс AsyncCSVParser, который асинхронно читает CSV-файл, валидирует строки по схеме (типы колонок), возвращает список словарей. Обработай ошибки: неправильный тип, пустые строки, кодировка. Добавь type hints."
MODEL = sys.argv[1] if len(sys.argv) > 1 else "deepseek-coder:33b"
LABEL = sys.argv[2] if len(sys.argv) > 2 else MODEL

def test_model(m, prompt, req_label=""):
    payload = {"model": m, "messages": [{"role": "user", "content": prompt}],
               "stream": True, "options": {"temperature": 0.3}}
    with open("C:\\tmp\\oe_test.json", "w") as f: json.dump(payload, f)

    t0 = time.time()
    r = subprocess.run(["curl", "--max-time", "1200", "-X", "POST",
        "-H", "Content-Type: application/json; charset=utf-8",
        "--data-binary", "@C:\\tmp\\oe_test.json", OLLAMA],
        capture_output=True, text=False, timeout=1200)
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

    info = f"[{req_label}] {m}: cold={ls:.1f}s prefix={ptok_s:.1f}tok/s gen={tok_s:.1f}tok/s chars={len(full)} total={total:.1f}s"
    print(info)
    return {"code": full, "chars": len(full), "cold_start": round(ls,1), "prefix": round(pe_s,1),
            "prefix_tok_s": round(ptok_s,1), "gen_tok_s": round(tok_s,1), "eval": ec,
            "prompt": pc, "gen_s": round(e_s,1), "total": round(total,1)}

# Выгружаем всё
for m in [MODEL, "mistral:7b", "north-mini-code-1.0:latest", "deepseek-r1:8b", "nemotron-3-nano:latest", "qwen3.6:latest"]:
    p = json.dumps({"model": m, "keep_alive": 0}).encode()
    subprocess.run(["curl", "-s", "-X", "POST", "-H", "Content-Type: application/json",
        "--data-binary", "-", "http://localhost:11434/api/generate"],
        input=p, capture_output=True, timeout=15)

print(f"\n=== {LABEL} ({MODEL}) ===")
print("1-й запрос (холодный старт):")
r1 = test_model(MODEL, TASK, "COLD")

print("2-й запрос (горячий старт):")
r2 = test_model(MODEL, TASK, "HOT")

# Сохраняем код
os.makedirs("F:/OLLAMA-LOCAL-ENSEMBLE/test_results", exist_ok=True)
with open(f"F:/OLLAMA-LOCAL-ENSEMBLE/test_results/{LABEL.replace(' ','_')}.py", "w", encoding="utf-8") as f:
    f.write(r1["code"])

print(f"\n=== ИТОГ {LABEL} ===")
print(f"Холодный старт: {r1['cold_start']}s | Префилл: {r1['prefix_tok_s']} tok/s")
print(f"Горячий старт:  {r2['cold_start']}s | Префилл: {r2['prefix_tok_s']} tok/s")
print(f"Генерация:      {r1['gen_tok_s']} tok/s ({r1['eval']} токенов за {r1['gen_s']}s)")
print(f"Код: {r1['chars']} chars | Всего: {r1['total']}s")

# Сохраняем метрики в JSON
results = {"model": MODEL, "label": LABEL,
    "cold_start": r1["cold_start"], "hot_start": r2["cold_start"],
    "prefix_tok_s_cold": r1["prefix_tok_s"], "prefix_tok_s_hot": r2["prefix_tok_s"],
    "gen_tok_s": r1["gen_tok_s"], "chars": r1["chars"], "eval": r1["eval"],
    "total_time_cold": r1["total"], "total_time_hot": r2["total"]}

with open(f"F:/OLLAMA-LOCAL-ENSEMBLE/test_results/{LABEL.replace(' ','_')}_metrics.json", "w") as f:
    json.dump(results, f, indent=2)
print(f"Метрики сохранены в F:/OLLAMA-LOCAL-ENSEMBLE/test_results/")
