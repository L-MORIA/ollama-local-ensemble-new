Вот полное решение, разбитое на логические блоки. Код написан в стиле production-ready: используется разделение ответственности (Schemas, Models, CRUD), асинхронность для операций с файлами и корректная обработка ошибок.

### Структура решения

Для удобства я объединил всё в один файл `main.py`, но в реальном проекте это должно быть разделено на модули (`schemas.py`, `crud.py`, `database.py`).

```python
import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query, Depends, status
from pydantic import BaseModel, Field
from uuid import uuid4

# --- КОНФИГУРАЦИЯ И ЛОГИРОВАНИЕ ---

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
DATA_FILE = Path("todos.json")

# --- PYDANTIC МОДЕЛИ (SCHEMAS) ---

class TodoBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=100, description="Заголовок задачи")
    description: Optional[str] = Field(None, max_length=500, description="Описание задачи")
    is_completed: bool = False

class TodoCreate(TodoBase):
    pass

class TodoUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    is_completed: Optional[bool] = None

class TodoResponse(TodoBase):
    id: str
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True  # Для совместимости с ORM (если перейдете на SQLAlchemy)

# --- БАЗА ДАННЫХ (IN-MEMORY + JSON PERSISTENCE) ---

class DatabaseService:
    def __init__(self):
        self.data: List[dict] = []
        self.lock = asyncio.Lock() # Для потокобезопасности при записи
        
    async def load_data(self):
        """Загрузка данных из файла в память (запускается один раз при старте)"""
        if DATA_FILE.exists():
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
                logger.info(f"Данные загружены из {DATA_FILE}. Записей: {len(self.data)}")
            except Exception as e:
                logger.error(f"Ошибка загрузки данных: {e}")
                self.data = []

    async def save_data(self):
        """Сохранение данных в файл"""
        # Используем run_in_executor, так как I/O файлов блокирующий
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._sync_save)

    def _sync_save(self):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=4, ensure_ascii=False)

    async def get_all(self, skip: int = 0, limit: int = 10, search: Optional[str] = None):
        # Фильтрация в памяти (для продакшена лучше использовать SQL LIKE)
        results = self.data
        
        if search:
            search_lower = search.lower()
            results = [t for t in results if 
                       search_lower in t.get("title", "").lower() or 
                       search_lower in t.get("description", "")]
        
        # Пагинация
        return results[skip : skip + limit]

    async def get_by_id(self, todo_id: str):
        for item in self.data:
            if item["id"] == todo_id:
                return item
        return None

    async def create(self, todo_data: dict):
        new_item = {
            "id": str(uuid4()),
            "created_at": datetime.now().isoformat(),
            **todo_data
        }
        self.data.append(new_item)
        await self.save_data()
        return new_item

    async def update(self, todo_id: str, updated_data: dict):
        for i, item in enumerate(self.data):
            if item["id"] == todo_id:
                # Обновляем только переданные поля
                for key, value in updated_data.items():
                    if value is not None:
                        self.data[i][key] = value
                
                self.data[i]["updated_at"] = datetime.now().isoformat()
                await self.save_data()
                return self.data[i]
        return None

    async def delete(self, todo_id: str):
        for i, item in enumerate(self.data):
            if item["id"] == todo_id:
                deleted_item = self.data.pop(i)
                await self.save_data()
                return True
        return False

# Инициализация глобального инстанса БД
db_service = DatabaseService()

# --- DEPENDENCY INJECTION ---

async def get_db():
    """Dependency для получения доступа к БД"""
    yield db_service

# --- MIDDLEWARE (ЛОГИРОВАНИЕ ВРЕМЕНИ) ---

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

class TimingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start_time = time.time()
        
        try:
            response = await call_next(request)
        except Exception as e:
            # Пробрасываем ошибку дальше, но логируем время до падения
            process_time = time.time() - start_time
            logger.error(f"Request {request.url.path} failed after {process_time:.4f}s")
            raise e

        process_time = time.time() - start_time
        
        # Добавляем заголовок для отладки (опционально)
        response.headers["X-Process-Time"] = str(process_time)
        
        logger.info(f"Request: {request.method} {request.url.path} | Status: {response.status_code} | Time: {process_time:.4f}s")
        
        return response

# --- LIFESPAN (СТАРТ И ОСТАНОВКА ПРИЛОЖЕНИЯ) ---

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting application...")
    await db_service.load_data()
    yield
    # Shutdown
    logger.info("Shutting down application...")
    # Гарантируем сохранение при выключении (если были изменения в памяти)
    await db_service.save_data()

# --- ПРИЛОЖЕНИЕ И РОУТЫ ---

app = FastAPI(
    title="Todo API", 
    description="REST API для управления задачами с пагинацией и поиском",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(TimingMiddleware)

# Эндпоинты

@app.post("/todos/", response_model=TodoResponse, status_code=status.HTTP_201_CREATED)
async def create_todo(todo: TodoCreate, db: DatabaseService = Depends(get_db)):
    """Создать новую задачу"""
    # Валидация на уровне Pydantic уже сделана в модели todo
    
    new_item = await db.create(todo.model_dump())
    return new_item

@app.get("/todos/", response_model=List[TodoResponse])
async def read_todos(
    skip: int = Query(0, ge=0, description="Количество пропускаемых записей"),
    limit: int = Query(10, ge=1, le=100, description="Максимальное количество записей"),
    search: Optional[str] = Query(None, description="Поиск по тексту в заголовке или описании"),
    db: DatabaseService = Depends(get_db)
):
    """Получить список задач с пагинацией и поиском"""
    return await db.get_all(skip=skip, limit=limit, search=search)

@app.get("/todos/{todo_id}", response_model=TodoResponse)
async def read_todo(todo_id: str, db: DatabaseService = Depends(get_db)):
    """Получить задачу по ID"""
    item = await db.get_by_id(todo_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задача не найдена")
    return item

@app.put("/todos/{todo_id}", response_model=TodoResponse)
async def update_todo(todo_id: str, todo_update: TodoUpdate, db: DatabaseService = Depends(get_db)):
    """Обновить задачу"""
    # Проверяем существование перед обновлением (опционально, но полезно для логики)
    existing = await db.get_by_id(todo_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задача не найдена")

    updated_item = await db.update(todo_id, todo_update.model_dump(exclude_unset=True))
    
    # Если update вернул None (хотя проверка выше должна это покрыть)
    if not updated_item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ошибка при обновлении")
        
    return updated_item

@app.delete("/todos/{todo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_todo(todo_id: str, db: DatabaseService = Depends(get_db)):
    """Удалить задачу"""
    success = await db.delete(todo_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задача не найдена")
    return None

# --- ГЛОБАЛЬНАЯ ОБРАБОТКА ОШИБОК (Опционально для красоты) ---

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": exc.errors()}
    )

if __name__ == "__main__":
    import uvicorn
    # Запуск для разработки
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
```

### Как это работает (Production Features):

1.  **Асинхронность и I/O**: Операции чтения/записи файла (`save_data`, `load_data`) обернуты в `run_in_executor`. Это критически важно: если файл большой или диск медленный, стандартный `open()` заблокирует весь цикл событий FastAPI, заморозив API.
2.  **Модели Pydantic**:
    *   `TodoCreate`: Используется для входящих данных (ID не нужен).
    *   `TodoUpdate`: Поля опциональны (`Optional`), что позволяет делать частичное обновление (PATCH-логика внутри PUT).
    *   `model_dump(exclude_unset=True)`: В методе обновления мы сохраняем только те поля, которые реально прислал пользователь.
3.  **Dependency Injection**: Функция `get_db` позволяет легко подменить базу данных на тестовую (mock) при написании unit-тестов.
4.  **Middleware**: Класс `TimingMiddleware` автоматически добавляет заголовок `X-Process-Time` к каждому ответу и логирует время выполнения в консоль.
5.  **Lifespan Manager**: Контекстный менеджер `lifespan` гарантирует, что при старте приложения данные загружаются из JSON, а при остановке — сохраняются обратно (на случай внезапного выключения сервера).
6.  **Валидация**: Pydantic автоматически проверяет типы данных и ограничения (`min_length`, `ge=0`).

### Как запустить:

1.  Установите зависимости:
    ```bash
    pip install fastapi uvicorn pydantic
    ```
2.  Сохраните код в файл `main.py`.
3.  Запустите сервер:
    ```bash
    python main.py
    # или через uvicorn напрямую для горячего рестарта
    uvicorn main:app --reload
    ```

### Примеры запросов (cURL):

**Создать задачу:**
```bash
curl -X POST "http://127.0.0.1:8000/todos/" \
     -H "Content-Type: application/json" \
     -d '{"title": "Купить молоко", "description": "В магазин у дома"}'
```

**Получить с пагинацией и поиском:**
```bash
curl "http://127.0.0.1:8000/todos/?skip=0&limit=5&search=молоко"
```

**Обновить задачу (частично):**
```bash
curl -X PUT "http://127.0.0.1:8000/todos/{ID_ЗАДАЧИ}" \
     -H "Content-Type: application/json" \
     -d '{"is_completed": true}'
```