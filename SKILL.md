---
name: ollama-local-ensemble
description: "Локальный ансамбль AI для генерации кода на базе Ollama"
version: 1.0.0
author: L-MORIA
platforms: [windows, linux, macos]
---

# OLLAMA LOCAL ENSEMBLE

## Состав

- **Арбитр:** Qwen3.6 (22.3GB, MoE, 42 tok/s)
- **W1:** DeepSeek-Coder 33B (17.5GB, 3.5 tok/s)
- **W2:** North-Mini-Code 1.0 (17.3GB, 48 tok/s)
- **W5:** Nemotron-3-Nano (22.6GB, 37 tok/s)
- **W6:** Qwen3.6 (22.3GB, 42 tok/s)

## Системные требования

- Ollama 0.30.11+
- RTX 5060 Ti 16GB VRAM (или аналог)
- 32+ GB RAM (рекомендуется 64+)
- 150+ GB свободного места для моделей

## Переменные окружения

```bash
OLLAMA_NUM_GPU_LAYERS=999    # Все слои на GPU
OLLAMA_KEEP_IN_MEMORY=1      # Держать модель в памяти
OLLAMA_THREAD_COUNT=10       # CPU потоки для offload
```

## Запуск

```bash
python scripts/run_ensemble.py "Твоя задача"
```
