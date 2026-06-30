#!/usr/bin/env python
"""SUPER MAX 3x3+1 — run 9+1 workers + primary/fallback arbiter"""
import json, subprocess, sys, time, urllib.request, os

LMS = os.path.join(os.path.expanduser("~"), ".lmstudio", "bin", "lms.exe")
LM_API = "http://localhost:1234/v1"
OLLAMA_API = "http://localhost:11434/api/generate"

# Режимы: normal, full (с 122B), offline (локальные + 122B арбитр)
MODE = "normal"
if "--full" in sys.argv: MODE = "full"; sys.argv.remove("--full")
if "--offline" in sys.argv: MODE = "offline"; sys.argv.remove("--offline")
DRY_RUN = "--dry-run" in sys.argv
if DRY_RUN: sys.argv.remove("--dry-run")

TASK = sys.argv[1] if len(sys.argv) > 1 else 'Write a Python function to check if a string is a palindrome.'


WORKERS = {
    "normal": [("A","openai/gpt-oss-120b","GPT-OSS 120B","lm"),("B","qwen3.6-35b-a3b-claude-4.7-opus-reasoning-distilled@q5_k_m","Qwen3.6-Claude4.7","lm"),("C","qwen3-coder-next-ud","Qwen3-Coder-Next","lm"),("F","glm-4.7:cloud","GLM 4.7 756B","ol"),("G","qwen3-coder:480b-cloud","Qwen3-Coder 480B","ol"),("H","minimax-m3:cloud","MiniMax M3","ol"),("D","deepseek-v4-flash-free","DeepSeek V4 Flash","oc"),("E","big-pickle","Big Pickle","oc"),("I","mimo-v2.5-free","Mimo V2.5","oc")],
    "full": [("A","openai/gpt-oss-120b","GPT-OSS 120B","lm"),("B","qwen3.6-35b-a3b-claude-4.7-opus-reasoning-distilled@q5_k_m","Qwen3.6-Claude4.7","lm"),("C","qwen3-coder-next-ud","Qwen3-Coder-Next","lm"),("J","qwen3.5-122b-a10b-abliterated-v1-i1","Qwen3.5-122B-abliterated","lm"),("F","glm-4.7:cloud","GLM 4.7 756B","ol"),("G","qwen3-coder:480b-cloud","Qwen3-Coder 480B","ol"),("H","minimax-m3:cloud","MiniMax M3","ol"),("D","deepseek-v4-flash-free","DeepSeek V4 Flash","oc"),("E","big-pickle","Big Pickle","oc"),("I","mimo-v2.5-free","Mimo V2.5","oc")],
    "offline": [("A","openai/gpt-oss-120b","GPT-OSS 120B","lm"),("B","qwen3.6-35b-a3b-claude-4.7-opus-reasoning-distilled@q5_k_m","Qwen3.6-Claude4.7","lm"),("C","qwen3-coder-next-ud","Qwen3-Coder-Next","lm")],
}

# Pre-flight: check worker models are ready
import pathlib
PREFLIGHT = str(pathlib.Path.home() / 'AppData' / 'Local' / 'hermes' / 'profiles' / 'old-laptop' / 'skills' / 'mlops' / 'super-max-preflight' / 'scripts' / 'super_max_preflight.py')
print('Pre-flight check...', end=' ', flush=True)
model_names = [m for _,m,p,_ in WORKERS[MODE] if p == 'lm']
pf = subprocess.run([sys.executable, PREFLIGHT] + model_names, capture_output=True, text=True, timeout=60)
if pf.returncode != 0:
    print('FAIL')
    print(pf.stdout)
    print(pf.stderr)
    sys.exit(1)
print('OK')
if DRY_RUN:
    print('Dry-run mode – preflight passed, stopping before model load.')
    sys.exit(0)

ARBITER_CLOUD = "nemotron-3-ultra-free"
ARBITER_FALLBACK = "qwen3.5-122b-a10b-abliterated-v1-i1"

def qlm(m,t):
    p=json.dumps({"model":m,"messages":[{"role":"user","content":t}],"max_tokens":800,"temperature":0.3}).encode()
    r=urllib.request.Request(f"{LM_API}/chat/completions",data=p,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(r,timeout=300) as resp:
        return json.loads(resp.read())["choices"][0]["message"].get("content","")

def qoll(m,t):
    p=json.dumps({"model":m,"prompt":t,"stream":False}).encode()
    r=urllib.request.Request(OLLAMA_API,data=p,headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(r,timeout=120) as resp:
        return json.loads(resp.read()).get("response","")

results={}
ts=time.time()

for l,m,n,p in WORKERS[MODE]:
    subprocess.run([LMS,"unload","--all"],capture_output=True);time.sleep(1)
    t0=time.time()
    if p=="ol": c=qoll(m,TASK)
    elif p=="oc":
        r=subprocess.run(["hermes","chat","-q",TASK,"--provider","opencode-zen","-m",m],capture_output=True,text=True,timeout=120)
        c=r.stdout
    else:
        if l=="A" or l=="J":
            try: qlm(m,"warmup",60)
            except: pass
        else:
            subprocess.run([LMS,"load",m],capture_output=True,timeout=180)
        c=qlm(m,TASK)
    results[l]=(n,p,f"{time.time()-t0:.1f}s",len(c),c)
    print(f"[{l}] {n}: {time.time()-t0:.1f}s {len(c)}c")
# Arbiter
print(f"\nArbiter: {ARBITER_CLOUD}...",end=" ",flush=True)
try:
    t0=time.time()
    ap="Evaluate coding solutions:\n"+("\n".join([f"{l}: {results[l][4]}" for l in results]))
    r=subprocess.run(["hermes","chat","-q",ap,"--provider","opencode-zen","-m",ARBITER_CLOUD],capture_output=True,text=True,timeout=150)
    print(f"{time.time()-t0:.1f}s")
    arb_out=r.stdout
except:
    print(f"Cloud arbiter unavailable. Fallback to {ARBITER_FALLBACK}...")
    t0=time.time()
    subprocess.run([LMS,"load",ARBITER_FALLBACK],capture_output=True,timeout=180)
    ap="Evaluate coding solutions:\n"+("\n".join([f"{l}: {results[l][4]}" for l in results]))
    c=qlm(ARBITER_FALLBACK,ap+"\nVERDICT: A/B/C... REASONING: 3 sentences")
    arb_out=c
    print(f"{time.time()-t0:.1f}s")

# Final table
print("\n"+"="*80+"\n  SUPER MAX "+MODE.upper()+" — RESULTS\n"+"="*80)
print(f"{'#':3s} {'MODEL':35s} {'PROV':10s} {'TIME':8s} {'CHARS':6s}")
for l in [k for k in "ABCDEFGHIJ" if k in results]:
    print(f"  {l:3s} {results[l][0]:35s} {results[l][1]:10s} {results[l][2]:>8s} {str(results[l][3]):>6s}")

# Arbiter verdict
for marker in ["VERDICT","RATING","WINNER","REASONING"]:
    idx=arb_out.find(marker)
    if idx>0: print(f"\n{arb_out[idx:idx+500]}"); break
else:
    print(f"\nArbiter output: {arb_out[-500:]}")

print(f"\nTotal: {time.time()-ts:.0f}s ({MODE} mode)")
subprocess.run([LMS,"unload","--all"],capture_output=True)
