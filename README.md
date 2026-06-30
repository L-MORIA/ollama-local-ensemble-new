# OLLAMA LOCAL ENSEMBLE 🤖

Локальный ансамбль AI-моделей для генерации и синтеза кода на базе **Ollama**.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)

---

## Состав

| Роль | Модель | Размер | Архитектура | tok/s | Оценка |
|------|--------|--------|-------------|-------|--------|
| 🏆 **Арбитр** | **Qwen3.6** | 22.3 GB | MoE | 42 | Синтез решений |
| ✅ **W5** | **Nemotron 3 Nano** | 22.6 GB | MoE (Nvidia) | 37 | **31.3/40** |
| ✅ **W6** | **Qwen3.6** | 22.3 GB | MoE | 42 | **31.3/40** |
| ✅ **W2** | **North Mini Code 1.0** | 17.3 GB | Dense | 48 | 25.3/40 |
| ✅ **W1** | **DeepSeek Coder 33B** | 17.5 GB | Dense | 3.5 | 23.8/40 |
| ❌ W3 | DeepSeek R1 8B | 4.9 GB | Dense | 61 | 16.8/40 |
| ❌ W4 | Mistral 7B | 4.1 GB | Dense | 79 | 16.5/40 |

---

## Как это работает

```
Пользователь → Qwen3.6 (арбитр) → разбор задачи
                ↓
    ┌──────┬──────┬──────┬──────┐
    │  W1  │  W2  │  W5  │  W6  │  ← параллельная генерация
    └──┬───┴──┬───┴──┬───┴──┬───┘
       │     │     │     │
    ┌──┴─────┴─────┴─────┴──────┐
    │    Qwen3.6 (арбитр)        │  ← анализ 4 решений
    └──────────┬────────────────-┘
               ↓
         Лучшее решение
```

---

## Системные требования

- **Ollama 0.30.11+** ([установка](https://ollama.ai/download))
- **GPU:** 16GB+ VRAM (RTX 5060 Ti / RTX 4090 / аналоги)
- **RAM:** 32+ GB (96 GB оптимально)
- **Диск:** 150+ GB свободного места

---

## Быстрый старт

### 1. Настройка Ollama

```bash
# Windows (PowerShell)
setx OLLAMA_NUM_GPU_LAYERS 999
setx OLLAMA_KEEP_IN_MEMORY 1
setx OLLAMA_THREAD_COUNT 10

# Linux/macOS
export OLLAMA_NUM_GPU_LAYERS=999
export OLLAMA_KEEP_IN_MEMORY=1
export OLLAMA_THREAD_COUNT=10

# Запуск сервера
ollama serve
```

### 2. Загрузка моделей

```bash
ollama pull nemotron-3-nano:latest
ollama pull qwen3.6:latest
ollama pull north-mini-code-1.0:latest
ollama pull deepseek-coder:33b
```

### 3. Запуск ансамбля

```bash
python scripts/run_ensemble.py "Напиши FastAPI-приложение для управления задачами"
```

---

## Результаты тестов (сводка)

| Модель | Средняя задача | Сложная задача | Среднее | Хол.старт | Ген tok/s |
|--------|---------------|----------------|---------|-----------|-----------|
| **W5 Nemotron 3 Nano** | **31.5/40** 🥇 | 31.0/40 🥈 | **31.3/40** 🏆 | 35-42s | 37 |
| **W6 Qwen3.6** | 28.5/40 | **34.0/40** 🥇 | **31.3/40** 🏆 | 35-39s | 42 |
| W2 North Mini Code | 28.5/40 | 22.0/40 | 25.3/40 | 28-32s | 47 |
| W1 DeepSeek Coder 33B | 25.5/40 | 22.0/40 | 23.8/40 | 0-22s | 3.5 |

Полный отчёт: [TEST_REPORT.md](TEST_REPORT.md)

---

## Проблемы и решения

| Проблема | Решение |
|----------|---------|
| Пустые ответы от API Ollama | Переход на `/api/generate` через urllib.request |
| Некорректный замер холодного старта | Принудительная выгрузка всех моделей перед каждым тестом |
| Долгое выполнение (4 часа без результата) | Протокол: план → 1 шаг → отчёт → одобрение |
| Бесполезные keyword-оценки | Замена на LLM-арбитра с 4 критериями |

---

## Структура проекта

```
F:/OLLAMA-LOCAL-ENSEMBLE/
├── scripts/
│   ├── run_ensemble.py       # Главный скрипт ансамбля
│   ├── test_model.py         # Шаблон тестирования модели
│   ├── test_model_hard.py    # Тест на сложной задаче
│   ├── run_arbiter.py        # Запуск арбитра
│   └── run_arbiter_hard.py   # Арбитр на сложной задаче
├── references/
│   └── super_max_run.py      # Референс из SUPER-MAX-ENSEMBLE
├── test_results/             # Результаты теста 1 (средняя задача)
├── test_results_hard/        # Результаты теста 2 (сложная задача)
├── SKILL.md                  # Навык Hermes
├── ARCHITECTURE.md           # Архитектура
├── TEST_REPORT.md           # Полный отчёт
├── DEVELOPMENT_LOG.md        # Лог разработки
├── AGENTS.md                 # Инструкции для агентов
└── README.md                 # Этот файл
```

---

## Лицензия

MIT License — Copyright (c) 2026 L-MORIA

---

## Автор

[L-MORIA](https://github.com/L-MORIA) — тестирование, архитектура и разработка
