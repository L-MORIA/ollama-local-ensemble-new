#!/usr/bin/env python
"""OLLAMA LOCAL ENSEMBLE — 4 workers + 1 arbiter"""
import json, subprocess, sys, time, os

OLLAMA = "http://localhost:11434/api/chat"

WORKERS = [
    ("W1", "deepseek-coder:33b", "DeepSeek Coder 33B"),
    ("W2", "north-mini-code-1.0:latest", "North Mini Code 1.0"),
    ("W5", "nemotron-3-nano:latest", "Nemotron 3 Nano"),
    ("W6", "qwen3.6:latest", "Qwen3.6"),
]
ARBITER = "qwen3.6:latest"

TASK = sys.argv[1] if len(sys.argv) > 1 else input("Введите задачу: ")

def qoll(m, t, timeout=600):
    p = json.dumps({"model":m,"messages":[{"role":"user","content":t}],"stream":False,"options":{"temperature":0.3}}).encode()
    r = subprocess.run(['curl','-s','--max-time',str(timeout),'-X','POST','-H','Content-Type: application/json',
        '--data-binary','-', OLLAMA], input=p, capture_output=True, timeout=timeout+10)
    d = json.loads(r.stdout)
    return d.get('message',{}).get('content','')

print("="*60)
print("  OLLAMA LOCAL ENSEMBLE")
print("="*60)
print(f"Задача: {TASK[:80]}...\n")

results = {}
for wid, mname, mlabel in WORKERS:
    print(f"[{wid}] {mlabel}... ", end="", flush=True)
    t0 = time.time()
    code = qoll(mname, TASK)
    t = time.time() - t0
    results[wid] = (mlabel, len(code), code)
    print(f"{t:.1f}s ({len(code)} chars)")

# Arbiter
print(f"\n[{ARBITER}] Анализ решений... ", end="", flush=True)
ap = "Evaluate these coding solutions. Pick the best one.\n\nTask: " + TASK + "\n\n"
for wid in results:
    ap += f"\n--- Solution {wid} ---\n{results[wid][2][:2000]}\n"
ap += "\nVERDICT: which solution is best? REASONING:"

t0 = time.time()
verdict = qoll(ARBITER, ap, timeout=600)
print(f"{time.time()-t0:.1f}s")

print("\n" + "="*60)
print("  RESULTS")
print("="*60)
for wid in ["W1","W2","W5","W6"]:
    if wid in results:
        print(f"  {wid}: {results[wid][0]} — {results[wid][1]} chars")
print(f"\nVerdict from {ARBITER}:")
for line in verdict[-500:].split("\n"):
    print(f"  {line}")
