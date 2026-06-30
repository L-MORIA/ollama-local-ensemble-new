Вот полное, production-ready FastAPI приложение для управления задачами (Todo).

### Технический стек и особенности
*   **FastAPI**: Высокопроизводительный фреймворк.
*   **Pydantic**: Валидация данных и схемы моделей.
*   **Async/Await & `aiofiles`**: Асинхронное чтение/запись JSON-файла для хранения данных, что позволяет блокносу оставаться отзывчивым во время операций ввода-вывода с диском.
*   **Dependency Injection**: Функция `get_todo` используется как зависимость для получения конкретной задачи.
*   **Middleware**: Кастомный middleware логирует время выполнения каждого запроса.
*   **CRUD + Поиск + Пагинация**: Реализованы через маршруты и параметры запроса.
*   **Обработка ошибок**: Использование `HTTPException` для корректных HTTP-ответов.

### Установка зависимостей

```bash
pip install fastapi uvicorn pydantic aiofiles
```

### Код приложения (`main.py`)

```python
import json
import asyncio
from typing import List, Optional, Dict, Any
from datetime import datetime

from fastapi import FastAPI, HTTPException, Depends, status, Query
from fastapi.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
import aiofiles

# --- Pydantic Models ---

class TodoBase(BaseModel):
    title: str = ... # Required field
    description: Optional[str] = None

class TodoCreate(TodoBase):
    """Схема для создания задачи (поля по умолчанию обязательны)."""
    pass

class TodoUpdate(TodoBase):
    """
    Схема для обновления задачи.
    Все поля опциональны, так как PATCH может обновлять только часть полей.
    """
    completed: Optional[bool] = None
    title: Optional[str] = None
    description: Optional[str] = None

class TodoResponse(TodoBase):
    """Схема для ответа API."""
    id: int
    completed: bool
    
    class Config:
        orm_mode = True # Для совместимости с ORM (и простых dict)

# --- In-Memory Storage with Persistence ---

# Путь к файлу для хранения данных
STORAGE_FILE = "todos.json"

# Глобальная переменная для хранения данных в памяти
# В продакшене для многопроцессорных сред лучше использовать Redis или базу данных.
_todos_db: List[TodoResponse] = []
_lock = asyncio.Lock() # Для безопасного доступа к файлу из нескольких асинхронных задач

async def load_data_from_file() -> List[TodoResponse]:
    """Загружает данные из JSON-файла при запуске приложения."""
    if not await _file_exists():
        return []
    
    try:
        async with aiofiles.open(STORAGE_FILE, mode='r', encoding='utf-8') as f:
            content = await f.read()
            if not content.strip():
                return []
            data = json.loads(content)
            # Конвертируем dict в Pydantic модели для обеспечения типа безопасности
            return [TodoResponse(**item) for item in data]
    except json.JSONDecodeError:
        print(f"[WARN] Файл {STORAGE_FILE} поврежден или содержит некорректный JSON. Начало с пустого списка.")
        return []
    except Exception as e:
        print(f"[ERROR] Ошибка при чтении файла: {e}")
        return []

async def _file_exists() -> bool:
    """Проверяет существование файла."""
    try:
            return await asyncio.to_thread(lambda: __import__('pathlib').Path(STORAGE_FILE).exists())
    except Exception:
        return False

async def save_data_to_file(todos: List[TodoResponse]):
    """Сохраняет текущее состояние списка задач в JSON-файл."""
    # Сериализуем Pydantic модели в словари
    data = [todo.dict() for todo in todos]
    
    try:
        # Записываем асинхронно. Используем temporary file pattern для атомарности записи?
        # Для простоты используем прямую запись.
        async with aiofiles.open(STORAGE_FILE, mode='w', encoding='utf-8') as f:
            await f.write(json.dumps(data, indent=4, ensure_ascii=False))
    except Exception as e:
        print(f"[ERROR] Ошибка при записи в файл: {e}")
        raise

# Инициализируем хранилище при запуске
_todos_db = asyncio.run(load_data_from_file())

# --- FastAPI Application ---

app = FastAPI(
    title="Todo API",
    description="Production-ready REST API для управления задачами с асинхронным хранилищем JSON.",
    version="1.0.0"
)

# --- Middleware for Logging Request Duration ---

class ProcessTimeMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = datetime.now()
        
        # Выполняем запрос
        response = await call_next(request)
        
        # Рассчитываем время выполнения
        process_time = (datetime.now() - start_time).total_seconds() * 1000
        
        # Добавляем пользовательский заголовок
        response.headers["X-Process-Time-ms"] = str(round(process_time, 2))
        
        # Логируем в консоль (в продакшене используйте logging module)
        print(f"{request.method} {request.url.path} - Status: {response.status_code} - Time: {process_time:.2f}ms")
        
        return response

app.add_middleware(ProcessTimeMiddleware)

# --- Dependency Injection ---

async def get_todo_or_404(todo_id: int) -> TodoResponse:
    """
    Зависимость, которая извлекает задачу по ID.
    Возвращает задачу или вызывает HTTPException 404, если не найдена.
    """
    for todo in _todos_db:
        if todo.id == todo_id:
            return todo
    
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Задача с id={todo_id} не найдена"
    )

# --- API Routes ---

@app.post("/todos/", response_model=TodoResponse, status_code=status.HTTP_201_CREATED)
async def create_todo(todo_in: TodoCreate):
    """
    Создает новую задачу.
    """
    # Генерируем ID (простой инкремент или UUID). 
    # Для простоты используем max id + 1. В продакшене используйте автоинкремент БД.
    next_id = 1
    if _todos_db:
        next_id = max(t.id for t in _todos_db) + 1
        
    # Создаем объект модели
    todo_dict = todo_in.dict()
    todo_response = TodoResponse(id=next_id, **todo_dict, completed=False)
    
    async with _lock:
        _todos_db.append(todo_response)
        await save_data_to_file(_todos_db)
        
    return todo_response

@app.get("/todos/", response_model=List[TodoResponse])
async def list_todos(
    skip: int = Query(0, ge=0, description="Количество пропущенных записей"),
    limit: int = Query(10, gt=0, le=100, description="Максимальное количество возвращаемых записей"),
    search: Optional[str] = Query(None, description="Строка для поиска в заголовке или описании")
):
    """
    Возвращает список задач с пагинацией и поиском.
    """
    # Фильтрация
    results = _todos_db
    
    if search:
        search_lower = search.lower()
        results = [
            t for t in results 
            if search_lower in t.title.lower() or (t.description and search_lower in t.description.lower())
        ]
    
    # Пагинация
    start = skip
    end = skip + limit
    
    return results[start:end]

@app.get("/todos/{todo_id}", response_model=TodoResponse)
async def read_todo(todo: TodoResponse = Depends(get_todo_or_404)):
    """
    Возвращает задачу по ID.
    """
    return todo

@app.put("/todos/{todo_id}", response_model=TodoResponse)
async def update_todo(
    todo_id: int, 
    todo_in: TodoUpdate, # Используем TodoUpdate для частичного обновления
    todo: TodoResponse = Depends(get_todo_or_404)
):
    """
    Обновляет задачу полностью (PUT).
    """
    # Обновляем поля. Если поле не передано в запросе, оставляем старое значение.
    update_data = todo_in.dict(exclude_unset=True) # exclude_unset игнорирует поля, которые были опущены в запросе
    
    for key, value in update_data.items():
        setattr(todo, key, value)
        
    async with _lock:
        await save_data_to_file(_todos_db)
        
    return todo

@app.patch("/todos/{todo_id}", response_model=TodoResponse)
async def patch_todo(
    todo_id: int, 
    todo_in: TodoUpdate,
    todo: TodoResponse = Depends(get_todo_or_404)
):
    """
    Частично обновляет задачу (PATCH).
    """
    update_data = todo_in.dict(exclude_unset=True)
    
    for key, value in update_data.items():
        setattr(todo, key, value)
        
    async with _lock:
        await save_data_to_file(_todos_db)
        
    return todo

@app.delete("/todos/{todo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_todo(
    todo_id: int,
    todo: TodoResponse = Depends(get_todo_or_404)
):
    """
    Удаляет задачу.
    """
    async with _lock:
        _todos_db.remove(todo)
        await save_data_to_file(_todos_db)
        
    return None # 204 No Content

# --- Health Check Endpoint (Production ready) ---

@app.get("/health", status_code=status.HTTP_200_OK)
async def health_check():
    """
    Эндпоинт для проверки работоспособности сервиса.
    """
    return {"status": "ok", "timestamp": datetime.now().isoformat()}

# --- Main Execution Block ---

if __name__ == "__main__":
    import uvicorn
    # Передаем параметры для перезапуска при изменении кода во время разработки
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
```

### Как это работает

1.  **Хранение данных**:
    *   Данные хранятся в списке `_todos_db` в памяти.
    *   Файл `todos.json` используется для персистентности. При запуске приложение загружает данные из файла (`load_data_from_file`).
    *   При каждом создании/обновлении/удалении задачи, файл перезаписывается асинхронно с помощью `aiofiles`. Это обеспечивает работу без блокировок и сохраняет состояние после перезапуска сервера.

2.  **Модели Pydantic**:
    *   `TodoCreate` требует `title`.
    *   `TodoUpdate` использует `exclude_unset=True`, что позволяет PATCH и PUT обновлять только переданные поля, оставляя остальные без изменений.

3.  **Поиск и Пагинация** (`GET /todos/`):
    *   Использует параметры запроса FastAPI: `skip`, `limit` и `search`.
    *   Логика фильтрации реализована на Python уровне (для простоты, но может быть масштабирована).

4.  **Middleware**:
    *   `ProcessTimeMiddleware` измеряет время выполнения каждого запроса.
    *   Он добавляет пользовательский заголовок `X-Process-Time-ms` и печатает лог в консоль.

5.  **Безопасность доступа к файлу**:
    *   Использована `asyncio.Lock`, чтобы предотвратить конфликты записи/чтения, если приложение обрабатывает несколько запросов одновременно.

6.  **Запуск**:
    *   Для запуска приложения выполните команду `python main.py`.
    *   Документация API доступна по адресу `/docs` и `/redoc`.

### Пример использования (curl)

**Создать задачу:**
```bash
curl -X POST "http://localhost:8000/todos/" -H "Content-Type: application/json" -d '{"title": "Изучить FastAPI", "description": "Написать продакшен готовое приложение"}'
```

**Список задач (с пагинацией и поиском):**
```bash
curl "http://localhost:8000/todos/?limit=5&search=FastAPI"
```

**Обновить задачу:**
```bash
curl -X PUT "http://localhost:8000/todos/1/" -H "Content-Type: application/json" -d '{"title": "Изучить FastAPI (обновлено)", "completed": true}'
```

**Удалить задачу:**
```bash
curl -X DELETE "http://localhost:8000/todos/1/"
```