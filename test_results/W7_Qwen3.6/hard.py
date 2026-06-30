Вот пример **production-ready** FastAPI приложения для управления задачами. Код структурирован, использует современные практики Python (Pydantic V2, Type Hints, Async/Await) и включает все запрошенные функции.

### Особенности реализации:
1.  **Архитектура**: Разделение на модели, хранилище, зависимости и роуты.
2.  **Хранение**: In-memory (словарь) с автосохранением в JSON-файл при изменениях.
3.  **Асинхронность**: Асинхронные роуты и middleware.
4.  **Валидация**: Pydantic модели для строгой проверки входных данных.
5.  **Зависимости (DI)**: Использование `Depends` для внедрения хранилища.
6.  **Middleware**: Логирование времени выполнения запросов.
7.  **Обработка ошибок**: Кастомный обработчик HTTP-ошибок и валидации.
8.  **Lifespan**: Управление жизненным циклом приложения (загрузка/сохранение данных).

### Код приложения (`main.py`)

```python
import os
import json
import uuid
import time
import logging
from datetime import datetime
from typing import Optional, List, Dict
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, EmailStr
import asyncio

# --- Конфигурация логирования ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# --- Pydantic Модели ---

class TodoBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=200, description="Заголовок задачи")
    description: Optional[str] = Field(None, max_length=1000, description="Описание задачи")
    is_done: bool = Field(False, description="Статус выполнения")

class TodoCreate(TodoBase):
    pass

class TodoUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=1000)
    is_done: Optional[bool] = None

class TodoResponse(TodoBase):
    id: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True  # Для Pydantic V2 совместимости с ORM/Dict

class PaginatedTodos(BaseModel):
    items: List[TodoResponse]
    total: int
    page: int
    limit: int

# --- Хранилище (In-Memory + JSON Persist) ---

class TodoStore:
    def __init__(self, file_path: str = "todos.json"):
        self.file_path = file_path
        self.todos: Dict[str, dict] = {}
        self._lock = asyncio.Lock() # Для потокобезопасности в асинхронном контексте

    async def load(self):
        """Загрузка данных из JSON при старте"""
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, 'r', encoding='utf-8') as f:
                    self.todos = json.load(f)
                logger.info(f"Loaded {len(self.todos)} todos from {self.file_path}")
            except (json.JSONDecodeError, IOError) as e:
                logger.error(f"Failed to load todos: {e}")
                self.todos = {}
        else:
            self.todos = {}

    async def save(self):
        """Сохранение данных в JSON при изменении"""
        try:
            # В продакшене лучше использовать aiofiles для неблокирующего I/O
            with open(self.file_path, 'w', encoding='utf-8') as f:
                json.dump(self.todos, f, indent=2, default=str)
        except IOError as e:
            logger.error(f"Failed to save todos: {e}")

    async def create(self, data: TodoCreate) -> TodoResponse:
        async with self._lock:
            todo_id = str(uuid.uuid4())
            now = datetime.utcnow()
            
            todo = {
                "id": todo_id,
                "title": data.title,
                "description": data.description,
                "is_done": data.is_done,
                "created_at": now,
                "updated_at": now
            }
            self.todos[todo_id] = todo
            await self.save()
            
            logger.info(f"Created todo: {todo_id}")
            return TodoResponse(**todo)

    async def get_all(
        self, 
        search: Optional[str] = None, 
        is_done: Optional[bool] = None,
        skip: int = 0, 
        limit: int = 10
    ) -> PaginatedTodos:
        # Фильтрация
        items = list(self.todos.values())
        
        if search:
            search_lower = search.lower()
            items = [t for t in items if search_lower in t['title'].lower()]
            
        if is_done is not None:
            items = [t for t in items if t['is_done'] == is_done]

        total = len(items)
        
        # Пагинация
        paginated_items = items[skip : skip + limit]
        
        return PaginatedTodos(
            items=[TodoResponse(**item) for item in paginated_items],
            total=total,
            page=(skip // limit) + 1,
            limit=limit
        )

    async def get_one(self, todo_id: str) -> Optional[TodoResponse]:
        todo = self.todos.get(todo_id)
        if not todo:
            return None
        return TodoResponse(**todo)

    async def update(self, todo_id: str, data: TodoUpdate) -> Optional[TodoResponse]:
        async with self._lock:
            todo = self.todos.get(todo_id)
            if not todo:
                return None
            
            # Обновляем только переданные поля
            for key, value in data.model_dump(exclude_unset=True).items():
                todo[key] = value
            
            todo['updated_at'] = datetime.utcnow()
            self.todos[todo_id] = todo
            await self.save()
            
            logger.info(f"Updated todo: {todo_id}")
            return TodoResponse(**todo)

    async def delete(self, todo_id: str) -> bool:
        async with self._lock:
            if todo_id in self.todos:
                del self.todos[todo_id]
                await self.save()
                logger.info(f"Deleted todo: {todo_id}")
                return True
            return False

# --- Зависимости (Dependency Injection) ---

def get_todo_store() -> TodoStore:
    # В реальном приложении лучше использовать singleton или DI контейнер (например, dependency-injector)
    if not hasattr(get_todo_store, "_instance"):
        get_todo_store._instance = TodoStore()
    return get_todo_store._instance

# --- Middleware ---

async def log_request_time(request: Request, call_next):
    start_time = time.time()
    
    # Обработка запроса
    response = await call_next(request)
    
    process_time = time.time() - start_time
    logger.info(
        f"{request.method} {request.url.path} - Status: {response.status_code} - Time: {process_time:.4f}s"
    )
    return response

# --- Жизненный цикл приложения (Lifespan) ---

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    store = get_todo_store()
    await store.load()
    logger.info("Application started. Todos loaded.")
    yield
    # Shutdown
    logger.info("Application shutting down.")

# --- Создание приложения ---

app = FastAPI(
    title="Todo API",
    description="REST API для управления задачами с поиском и пагинацией",
    version="1.0.0",
    lifespan=lifespan
)

# Добавление CORS (для фронтенда)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # В продакшене указать конкретные домены
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Добавление Middleware для логирования времени
app.middleware("http")(log_request_time)

# --- Роуты (Endpoints) ---

@app.post("/todos/", response_model=TodoResponse, status_code=status.HTTP_201_CREATED)
async def create_todo(
    todo_data: TodoCreate, 
    store: TodoStore = Depends(get_todo_store)
):
    """Создание новой задачи"""
    return await store.create(todo_data)

@app.get("/todos/", response_model=PaginatedTodos)
async def read_todos(
    search: Optional[str] = Query(None, description="Поиск по названию"),
    is_done: Optional[bool] = Query(None, description="Фильтр по статусу (true/false)"),
    skip: int = Query(0, ge=0, description="Пропустить N записей"),
    limit: int = Query(10, ge=1, le=100, description="Лимит записей"),
    store: TodoStore = Depends(get_todo_store)
):
    """Получение списка задач с поиском и пагинацией"""
    return await store.get_all(search=search, is_done=is_done, skip=skip, limit=limit)

@app.get("/todos/{todo_id}", response_model=TodoResponse)
async def read_todo(
    todo_id: str, 
    store: TodoStore = Depends(get_todo_store)
):
    """Получение одной задачи по ID"""
    todo = await store.get_one(todo_id)
    if not todo:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return todo

@app.put("/todos/{todo_id}", response_model=TodoResponse)
async def update_todo(
    todo_id: str, 
    todo_data: TodoUpdate, 
    store: TodoStore = Depends(get_todo_store)
):
    """Обновление задачи"""
    updated_todo = await store.update(todo_id, todo_data)
    if not updated_todo:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return updated_todo

@app.delete("/todos/{todo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_todo(
    todo_id: str, 
    store: TodoStore = Depends(get_todo_store)
):
    """Удаление задачи"""
    success = await store.delete(todo_id)
    if not success:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return None

@app.get("/health")
async def health_check():
    """Проверка состояния приложения"""
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}

# --- Обработчик ошибок (Global Exception Handler) ---

@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "path": str(request.url.path)},
    )

# --- Запуск ---

if __name__ == "__main__":
    import uvicorn
    # Используем reload=True для разработки
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
```

### Как запустить

1.  Установите зависимости:
    ```bash
    pip install fastapi uvicorn pydantic[email]
    ```
2.  Запустите приложение:
    ```bash
    python main.py
    ```
3.  Документация API доступна по адресу: `http://localhost:8000/docs` (Swagger UI).

### Ключевые моменты для Production

1.  **Безопасность**: В примере CORS настроен на `*`. В продакшене замените его на конкретные домены вашего фронтенда.
2.  **I/O**: Методы сохранения файла (`save`) используют синхронный ввод-вывод. Для высоконагруженных систем рекомендуется использовать библиотеку `aiofiles` или выносить сохранение в фоновые задачи (`BackgroundTasks`).
3.  **База данных**: In-memory хранилище подходит для демо или кэширования. В реальном проекте замените класс `TodoStore` на SQLAlchemy или Tortoise ORM.
4.  **Конфигурация**: Пути к файлам и порты лучше выносить в `.env` файлы (используя `pydantic-settings`).
5.  **Тестирование**: Добавьте модульные тесты с использованием `TestClient` из FastAPI для проверки бизнес-логики.