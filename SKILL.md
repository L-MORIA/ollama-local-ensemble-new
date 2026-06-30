---
name: ollama-local-ensemble
description: "Локальный ансамбль AI для генерации кода на базе Ollama: 4 воркера + арбитр-синтезатор qwen3.5:122b. Включает Ornith 35B (Qwen3.5-MoE agentic coding), Nemotron 3 Nano, North Mini Code, Qwen3.6."
version: 1.2.0
author: L-MORIA
platforms: [windows, linux, macos]
---

# OLLAMA LOCAL ENSEMBLE (NEW — июнь 2026)

## Состав

| Роль | Модель | Размер | Архитектура | tok/s | Оценка |
|------|--------|--------|-------------|-------|--------|
| 🏆 **Арбитр-синтезатор** | **Qwen3.5 122B** | 81 GB | MoE | 9.5 | Оценка + Синтез |
| ✅ **W1** | **Ornith 35B** | 21 GB | Qwen3.5-MoE | 50.2 | **35/40** 🏆 |
| ✅ **W2** | **North Mini Code 1.0** | 18 GB | Dense | 48 | 28/40 |
| ✅ **W5** | **Nemotron 3 Nano** | 24 GB | MoE (Nvidia) | 37 | 26/40 |
| ✅ **W6** | **Qwen3.6** | 23 GB | MoE | 42 | 26/40 |

## Ключевые особенности

- **Арбитр-синтезатор** (qwen3.5:122b) — 3 шага: оценка 4 критериями → синтез улучшенного кода → проверка ошибок
- **Ornith 35B** — agentic coding модель (Qwen3.5-MoE), 262K контекст, tools support, 50+ tok/s
- **keep_in_memory=1** — критически важно для горячего старта (0.4-0.6s load)
- **OLLAMA_NUM_GPU_LAYERS=999**, **OLLAMA_THREAD_COUNT=10** — оптимизация для больших MoE

## Системные требования

- Ollama 0.30.11+
- GPU: 16GB+ VRAM (RTX 5060 Ti / 4090)
- RAM: 32+ GB (96 GB для qwen3.5:122b)
- Диск: 150+ GB

## Переменные окружения

```bash
OLLAMA_NUM_GPU_LAYERS=999    # Все слои на GPU
OLLAMA_KEEP_IN_MEMORY=1      # Держать модель в памяти (горячий старт!)
OLLAMA_THREAD_COUNT=10       # CPU потоки для offload
```

## Запуск

```bash
python scripts/run_ensemble.py "Твоя задача"
```

## Метрики Ornith 35B

- **Холодный старт**: Load 32.2s | Prefill 131.4 tok/s | Gen 50.2 tok/s
- **Горячий старт**: Load 0.4s | Prefill 361.8 tok/s | Gen 53.7 tok/s
- **Контекст**: 262,144 токена
