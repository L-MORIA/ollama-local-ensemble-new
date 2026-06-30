#!/usr/bin/env python
"""Арбитр на сложной задаче — полные метрики"""
import json, subprocess, time, sys

ARBITER = sys.argv[1] if len(sys.argv) > 1 else "qwen3.6:latest"
LABEL = sys.argv[2] if len(sys.argv) > 2 else "ARBITER_qwen3.6"
base = "F:/OLLAMA-LOCAL-ENSEMBLE/test_results_hard"

with open(f"{base}/arbiter_prompt.txt") as f:
    prompt = f.read()

ALL_MODELS = ["deepseek-coder:33b","north-mini-code-1.0:latest","deepseek-r1:8b","mistral:7b","nemotron-3-nano:latest","qwen3.6:latest","qwen3.5:122b"]

print(f"Выгружаю все модели для холодного старта...")
for m in ALL_MODELS:
    p = json.dumps({"model": m, "keep_alive": 0}).encode()
    try:
        subprocess.run(["curl", "-s", "-X", "POST", "-H", "Content-Type: application/json",
            "--data-binary", "-", "http://localhost:11434/api/generate"],
            input=p, capture_output=True, timeout=10)
    except: pass
print("Готово\n")

def test(m, msg, label):
    payload = {"model": m, "messages": [{"role": "user", "content": msg}],
               "stream": True, "options": {"temperature": 0.2}}
    with open("C:\\tmp\\arb_hard.json", "w") as f: json.dump(payload, f)

    t0 = time.time()
    r = subprocess.run(["curl", "--max-time", "1800", "-X", "POST",
        "-H", "Content-Type: application/json; charset=utf-8",
        "--data-binary", "@C:\\tmp\\arb_hard.json",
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

    print(f"[{label}] {m}: cold={ls:.1f}s prefix={ptok_s:.1f}tok/s gen={tok_s:.1f}tok/s chars={len(full)} total={total:.1f}s")
    return {"code": full, "chars": len(full), "cold_start": round(ls,1),
            "prefix_tok_s": round(ptok_s,1), "gen_tok_s": round(tok_s,1),
            "eval": ec, "total": round(total,1)}

print(f"=== {LABEL} ===")
print(f"\n1-й запрос (холодный старт, промпт {len(prompt)} chars)...")
r1 = test(ARBITER, prompt, "COLD")

print(f"\n2-й запрос (горячий старт)...")
r2 = test(ARBITER, prompt, "HOT")

print(f"\n=== ИТОГ {LABEL} ===")
print(f"Холодный старт: {r1['cold_start']}s | Префилл холодный: {r1['prefix_tok_s']} tok/s")
print(f"Горячий старт:  {r2['cold_start']}s | Префилл горячий: {r2['prefix_tok_s']} tok/s")
print(f"Генерация:      {r1['gen_tok_s']} tok/s | Код: {r1['chars']} chars")

results = {"model": ARBITER, "label": LABEL,
    "cold_start": r1["cold_start"], "hot_start": r2["cold_start"],
    "prefix_tok_s_cold": r1["prefix_tok_s"], "prefix_tok_s_hot": r2["prefix_tok_s"],
    "gen_tok_s_cold": r1["gen_tok_s"], "gen_tok_s_hot": r2["gen_tok_s"],
    "chars_cold": r1["chars"], "chars_hot": r2["chars"],
    "total_time_cold": r1["total"], "total_time_hot": r2["total"]}
with open(f"{base}/{LABEL}_metrics.json", "w") as f: json.dump(results, f, indent=2)
with open(f"{base}/{LABEL}_verdict.txt", "w", encoding="utf-8") as f: f.write(r1["code"])
print(f"\nВердикт сохранён: {base}/{LABEL}_verdict.txt")

print(f"\n=== ВЕРДИКТ (первые 3000 chars) ===")
print(r1["code"][:3000])
