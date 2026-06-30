# OLLAMA LOCAL ENSEMBLE 🤖

Локальный ансамбль AI-моделей для генерации и синтеза кода на базе **Ollama** с **арбитр-синтезатором**.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)

---

## Состав (NEW — июнь 2026)

| Роль | Модель | Размер | Архитектура | tok/s | Оценка |
|------|--------|--------|-------------|-------|--------|
| 🏆 **Арбитр-синтезатор** | **Qwen3.5 122B** | 81 GB | MoE | 9.5 | Оценка + Синтез |
| ✅ **W1** | **Ornith 35B** | 21 GB | Qwen3.5-MoE | 50.2 | **35/40** 🏆 |
| ✅ **W2** | **North Mini Code 1.0** | 18 GB | Dense | 48 | 28/40 |
| ✅ **W5** | **Nemotron 3 Nano** | 24 GB | MoE (Nvidia) | 37 | 26/40 |
| ✅ **W6** | **Qwen3.6** | 23 GB | MoE | 42 | 26/40 |

---

## Как это работает

```
Пользователь → Qwen3.5:122b (арбитр-синтезатор) → разбор задачи
                ↓
    ┌──────┬──────┬──────┬──────┐
    │  W1  │  W2  │  W5  │  W6  │  ← параллельная генерация
    └──┬───┴──┬───┴──┬───┴──┬───┘
       │     │     │     │
    ┌──┴─────┴─────┴─────┴──────┐
    │  Qwen3.5:122b (арбитр)     │  ← ШАГ 1: Оценка 4 критериями
    │      + СИНТЕЗ               │  ← ШАГ 2: Итоговый улучшенный код
    └──────────┬────────────────-┘  ← ШАГ 3: Проверка ошибок
               ↓
         Лучшее решение + Синтез
```

**Арбитр-синтезатор** (в отличие от простого арбитра):
1. **ШАГ 1** — оценивает каждое решение по 4 критериям (Корректность, Читаемость, Производительность, Структура)
2. **ШАГ 2** — синтезирует ИТОГОВУЮ УЛУЧШЕННУЮ ВЕРСИЮ кода из лучших идей
3. **ШАГ 3** — проверяет итоговый код на ошибки

---

## Системные требования

- **Ollama 0.30.11+** ([установка](https://ollama.ai/download))
- **GPU:** 16GB+ VRAM (RTX 5060 Ti / RTX 4090 / аналоги)
- **RAM:** 32+ GB (96 GB оптимально для qwen3.5:122b — 81 GB)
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
ollama pull ornith:35b
ollama pull qwen3.5:122b
ollama pull nemotron-3-nano:latest
ollama pull qwen3.6:latest
ollama pull north-mini-code-1.0:latest
```

### 3. Запуск ансамбля

```bash
python scripts/run_ensemble.py "Напиши FastAPI-приложение для управления задачами"
```

---

## Результаты тестов (сводка — NEW состав)

| Модель | Оценка (1 тест) | Хол. старт | Гор. старт | Ген tok/s | Примечание |
|--------|-----------------|------------|------------|-----------|------------|
| **W1 Ornith 35B** | **35/40** 🏆 | 32.2s | 0.4s | 50.2 | Лучший воркер |
| **W6 Qwen3.6** | 26/40 | 35-39s | ~0.5s | 42 | |
| **W2 North Mini Code** | 28/40 | 28-32s | ~0.4s | 48 | Быстрый префилл |
| **W5 Nemotron 3 Nano** | 26/40 | 35-42s | ~0.5s | 37 | |
| 🏆 **Арбитр Qwen3.5:122b** | Синтез | 0.6s (load) | 0.6s | 9.5 | 13.5 мин на арбитраж |

Полный отчёт: [TEST_REPORT.md](TEST_REPORT.md)

---

## Метрики скорости (детально)

### Ornith 35B (Qwen3.5-MoE, 35B, 21 GB, Q4_K_M)
- **Холодный старт**: Load 32.2s | Prefill 131.4 tok/s | Gen 50.2 tok/s | Total 62.9s
- **Горячий старт**: Load 0.4s | Prefill 361.8 tok/s | Gen 53.7 tok/s | Total 17.5s
- **Контекст**: 262,144 токена (262K) — огромное окно!

### Qwen3.5:122b (MoE, 81 GB)
- **Холодный старт**: Load 0.6s | Prefill 16.5 tok/s | Gen 9.4 tok/s | Total 86.7s
- **Горячий старт**: Load 0.6s | Prefill 55.2 tok/s | Gen 9.7 tok/s | Total 134.7s
- Используется как **арбитр-синтезатор** (температура 0.2)

---

## Проблемы и решения

| Проблема | Решение |
|----------|---------|
| Пустые ответы от API Ollama | Переход на `--data-binary @file.json` с `charset=utf-8` |
| Некорректный замер холодного старта | Принудительная выгрузка всех моделей перед каждым тестом |
| Долгое выполнение (4 часа без результата) | Протокол: план → 1 шаг → отчёт → одобрение |
| Бесполезные keyword-оценки | Замена на LLM-арбитра с 4 критериями + синтез |
| qwen3.5:122b не принимает stdin | Временный файл + `--data-binary @file` |
| Ornith:35b требует правильный JSON | `Content-Type: application/json; charset=utf-8` |

---

## Структура проекта

```
F:/OLLAMA-LOCAL-ENSEMBLE-NEW/
├── scripts/
│   ├── run_ensemble.py       # Главный скрипт ансамбля (арбитр-синтезатор)
│   ├── test_model.py         # Шаблон тестирования модели
│   ├── test_model_hard.py    # Тест на сложной задаче
│   ├── run_arbiter.py        # Запуск арбитра (отдельно)
│   └── run_arbiter_hard.py   # Арбитр на сложной задаче
├── references/
│   └── super_max_run.py      # Референс из SUPER-MAX-ENSEMBLE
├── test_results/             # Результаты теста 1 (средняя задача)
├── test_results_hard/        # Результаты теста 2 (сложная задача)
├── SKILL.md                  # Навык Hermes
├── ARCHITECTURE.md           # Архитектура
├── TEST_REPORT.md            # Полный отчёт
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
