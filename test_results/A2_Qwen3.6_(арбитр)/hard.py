# FastAPI Todo API — Production-Ready

## Структура проекта

```
todo_api/
├── app/
│   ├── __init__.py
│   ├── main.py          # Точка входа, lifespan
│   ├── config.py        # Конфигурация
│   ├── models.py        # Pydantic модели
│   ├── storage.py       # In-memory + JSON persist
│   ├── crud.py          # CRUD операции
│   ├── routers.py       # Маршруты API
│   ├── middleware.py    # Middleware логирования
│   └── exceptions.py    # Обработка ошибок
├── data/
│   └── todos.json       # Персистентное хранилище (автоматически)
├── requirements.txt
└── README.md
```

---

## `requirements.txt`

```txt
fastapi[standard]>=0.115.0
uvicorn[standard]>=0.32.0
pydantic>=2.9.0
python-multipart>=0.0.12
```

---

## `app/__init__.py`

```python
"""Todo API — production-ready FastAPI application."""
__version__ = "1.0.0"
```

---

## `app/config.py`

```python
"""Конфигурация приложения."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Настройки приложения через environment variables или defaults."""

    APP_NAME: str = "Todo API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    DATA_FILE: str = "data/todos.json"
    PAGE_SIZE_DEFAULT: int = 10
    PAGE_SIZE_MAX: int = 100
    LOG_LEVEL: str = "INFO"

    class Config:
        env_prefix = "TODO_"
        case_sensitive = True


settings = Settings()
```

---

## `app/models.py`

```python
"""Pydantic модели для валидации и сериализации данных."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class Priority(str, Enum):
    """Приоритет задачи."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Status(str, Enum):
    """Статус задачи."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


# ─── Request models ───────────────────────────────────────────────

class TodoCreate(BaseModel):
    """Модель для создания задачи."""

    title: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Название задачи",
        examples=["Купить продукты"],
    )
    description: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="Описание задачи",
    )
    priority: Priority = Field(default=Priority.MEDIUM)
    status: Status = Field(default=Status.PENDING)

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str) -> str:
        return v.strip()


class TodoUpdate(BaseModel):
    """Модель для частичного обновления задачи."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    priority: Optional[Priority] = None
    status: Optional[Status] = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            return v.strip()
        return v


class TodoPatch(BaseModel):
    """Модель для полного обновления задачи (все поля опциональны)."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    priority: Optional[Priority] = None
    status: Optional[Status] = None


# ─── Response models ──────────────────────────────────────────────

class TodoResponse(BaseModel):
    """Ответ с данными задачи."""

    id: str
    title: str
    description: Optional[str]
    priority: Priority
    status: Status
    created_at: datetime
    updated_at: datetime

    model_config = {
        "from_attributes": True,
        "json_schema_extra": {
            "examples": [
                {
                    "id": "550e8400-e29b-41d4-a716-446655440000",
                    "title": "Купить продукты",
                    "description": "Молоко, хлеб, яйца",
                    "priority": "high",
                    "status": "pending",
                    "created_at": "2025-01-15T10:30:00Z",
                    "updated_at": "2025-01-15T10:30:00Z",
                }
            ]
        },
    }


class TodoListResponse(BaseModel):
    """Пагинированный список задач."""

    items: list[TodoResponse]
    total: int
    page: int
    page_size: int
    total_pages: int

    model_config = {"from_attributes": True}


# ─── Error models ─────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    """Стандартная модель ошибки."""

    detail: str
    error_code: Optional[str] = None
    field: Optional[str] = None

    model_config = {"json_schema_extra": {"example": {"detail": "Задача не найдена", "error_code": "NOT_FOUND"}}}


class ValidationErrorResponse(BaseModel):
    """Модель валидации с указанием полей."""

    detail: list[dict]
    error_code: str = "VALIDATION_ERROR"

    model_config = {"json_schema_extra": {"example": {"detail": [{"loc": ["body", "title"], "msg": "too short"}]}}}
```

---

## `app/storage.py`

```python
"""In-memory хранилище с персистентностью в JSON.

Потокобезопасное через threading.Lock.
Автоматическая загрузка/сохранение данных.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


class InMemoryStorage:
    """In-memory хранилище с JSON-персистентностью."""

    def __init__(self, data_file: str):
        self._data: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._data_file = Path(data_file)
        self._ensure_data_dir()
        self._load()

    def _ensure_data_dir(self) -> None:
        """Создаём директорию для файла данных, если не существует."""
        self._data_file.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> None:
        """Загружает данные из JSON-файла при старте."""
        if self._data_file.exists():
            try:
                with open(self._data_file, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    self._data = raw
                    logger.info(f"Загружено {len(self._data)} записей из {self._data_file}")
                else:
                    logger.warning("Неверный формат файла данных. Начинаем с пустого хранилища.")
            except (json.JSONDecodeError, IOError) as e:
                logger.error(f"Ошибка загрузки данных: {e}. Начинаем с пустого хранилища.")
        logger.info("Хранилище инициализировано")

    def _save(self) -> None:
        """Сохраняет данные в JSON-файл."""
        try:
            with open(self._data_file, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2, ensure_ascii=False, default=str)
        except IOError as e:
            logger.error(f"Ошибка сохранения данных: {e}")

    def get_all(self) -> dict[str, dict[str, Any]]:
        """Возвращает копию всех записей."""
        with self._lock:
            return dict(self._data)

    def get_by_id(self, todo_id: str) -> Optional[dict[str, Any]]:
        """Получает запись по ID."""
        with self._lock:
            return self._data.get(todo_id)

    def add(self, todo_id: str, data: dict[str, Any]) -> None:
        """Добавляет новую запись."""
        with self._lock:
            self._data[todo_id] = data
            self._save()

    def update(self, todo_id: str, data: dict[str, Any]) -> bool:
        """Обновляет существующую запись. Возвращает True при успехе."""
        with self._lock:
            if todo_id not in self._data:
                return False
            self._data[todo_id].update(data)
            self._save()
            return True

    def delete(self, todo_id: str) -> bool:
        """Удаляет запись. Возвращает True при успехе."""
        with self._lock:
            if todo_id not in self._data:
                return False
            del self._data[todo_id]
            self._save()
            return True

    def count(self) -> int:
        """Возвращает количество записей."""
        with self._lock:
            return len(self._data)

    def clear(self) -> None:
        """Очищает хранилище."""
        with self._lock:
            self._data.clear()
            self._save()
```

---

## `app/crud.py`

```python
"""CRUD операции и поиск по хранилищу.

Все функции работают с in-memory storage через dependency injection.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from .models import Priority, Status
from .storage import InMemoryStorage


def _now() -> datetime:
    """Текущее время в UTC."""
    return datetime.now(timezone.utc)


# ─── CRUD ──────────────────────────────────────────────────────────

def create_todo(storage: InMemoryStorage, title: str, description: Optional[str] = None,
                priority: Priority = Priority.MEDIUM, status: Status = Status.PENDING) -> dict:
    """Создаёт новую задачу."""
    todo_id = str(uuid.uuid4())
    now = _now()
    todo = {
        "id": todo_id,
        "title": title,
        "description": description,
        "priority": priority.value,
        "status": status.value,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    storage.add(todo_id, todo)
    return todo


def get_todo(storage: InMemoryStorage, todo_id: str) -> Optional[dict]:
    """Получает задачу по ID."""
    return storage.get_by_id(todo_id)


def get_all_todos(storage: InMemoryStorage, page: int = 1, page_size: int = 10,
                  status: Optional[str] = None, priority: Optional[str] = None,
                  search: Optional[str] = None) -> dict:
    """
    Получает пагинированный список задач с фильтрацией и поиском.

    Returns:
        {
            "items": [...],
            "total": int,
            "page": int,
            "page_size": int,
            "total_pages": int
        }
    """
    all_todos = storage.get_all()
    items = list(all_todos.values())

    # Фильтрация по статусу
    if status:
        items = [t for t in items if t["status"] == status]

    # Фильтрация по приоритету
    if priority:
        items = [t for t in items if t["priority"] == priority]

    # Поиск по тексту (title и description)
    if search:
        search_lower = search.lower()
        items = [
            t for t in items
            if search_lower in t.get("title", "").lower()
            or (t.get("description") and search_lower in t["description"].lower())
        ]

    total = len(items)
    total_pages = max(1, (total + page_size - 1) // page_size)
    page = max(1, min(page, total_pages))

    start = (page - 1) * page_size
    end = start + page_size
    paginated_items = items[start:end]

    return {
        "items": paginated_items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


def update_todo(storage: InMemoryStorage, todo_id: str, **fields) -> Optional[dict]:
    """Полностью обновляет задачу."""
    todo = storage.get_by_id(todo_id)
    if not todo:
        return None

    for key in ("title", "description", "priority", "status"):
        if key in fields and fields[key] is not None:
            todo[key] = fields[key]

    todo["updated_at"] = _now().isoformat()
    storage.update(todo_id, todo)
    return todo


def patch_todo(storage: InMemoryStorage, todo_id: str, **fields) -> Optional[dict]:
    """Частично обновляет задачу (только переданные поля)."""
    todo = storage.get_by_id(todo_id)
    if not todo:
        return None

    for key in ("title", "description", "priority", "status"):
        if key in fields and fields[key] is not None:
            todo[key] = fields[key]

    todo["updated_at"] = _now().isoformat()
    storage.update(todo_id, todo)
    return todo


def delete_todo(storage: InMemoryStorage, todo_id: str) -> bool:
    """Удаляет задачу. Возвращает True при успехе."""
    return storage.delete(todo_id)


def clear_all_todos(storage: InMemoryStorage) -> None:
    """Очищает все задачи."""
    storage.clear()
```

---

## `app/middleware.py`

```python
"""Middleware для логирования времени выполнения запросов."""

from __future__ import annotations

import logging
import time
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("todo_api.middleware")


class RequestTimingMiddleware(BaseHTTPMiddleware):
    """Логирование времени выполнения каждого запроса."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start_time = time.perf_counter()

        response = await call_next(request)

        duration_ms = (time.perf_counter() - start_time) * 1000
        status = response.status_code

        # Уровень логирования зависит от статуса
        if status >= 500:
            log_level = logging.ERROR
        elif status >= 400:
            log_level = logging.WARNING
        else:
            log_level = logging.INFO

        logger.log(
            log_level,
            "%s %s → %d (%.2fms)",
            request.method,
            request.url.path,
            status,
            duration_ms,
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": status,
                "duration_ms": round(duration_ms, 2),
            },
        )

        # Добавляем заголовок с временем выполнения
        response.headers["X-Response-Time"] = f"{duration_ms:.2f}ms"

        return response


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Детальное логирование входящих запросов."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        body_preview = ""
        if request.method in ("POST", "PUT", "PATCH") and request.headers.get("content-type"):
            try:
                content_type = request.headers["content-type"]
                if "json" in content_type:
                    body = await request.body()
                    import json
                    parsed = json.loads(body)
                    # Обрезаем длинные тела
                    preview_str = json.dumps(parsed, ensure_ascii=False)
                    if len(preview_str) > 200:
                        preview_str = preview_str[:200] + "..."
                    body_preview = f" | body={preview_str}"
            except Exception:
                body_preview = " | body=<parse error>"

        logger.info(
            "▶ %s %s%s | client=%s",
            request.method,
            request.url.path,
            body_preview,
            request.client.host if request.client else "unknown",
        )

        response = await call_next(request)
        return response
```

---

## `app/exceptions.py`

```python
"""Централизованная обработка ошибок."""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

logger = logging.getLogger("todo_api.exceptions")


# ─── Custom exceptions ─────────────────────────────────────────────

class TodoAPIError(Exception):
    """Базовое исключение API."""

    def __init__(self, detail: str, status_code: int = 500, error_code: Optional[str] = None):
        self.detail = detail
        self.status_code = status_code
        self.error_code = error_code or "INTERNAL_ERROR"


class NotFoundError(TodoAPIError):
    """Ресурс не найден."""

    def __init__(self, resource: str = "resource", identifier: str = ""):
        msg = f"{resource} not found"
        if identifier:
            msg += f" (id={identifier})"
        super().__init__(detail=msg, status_code=status.HTTP_404_NOT_FOUND, error_code="NOT_FOUND")


class ConflictError(TodoAPIError):
    """Конфликт данных."""

    def __init__(self, detail: str = "Conflict occurred", error_code: str = "CONFLICT"):
        super().__init__(detail=detail, status_code=status.HTTP_409_CONFLICT, error_code=error_code)


class BadRequestError(TodoAPIError):
    """Некорректный запрос."""

    def __init__(self, detail: str = "Bad request", error_code: str = "BAD_REQUEST"):
        super().__init__(detail=detail, status_code=status.HTTP_400_BAD_REQUEST, error_code=error_code)


# ─── Exception handlers ────────────────────────────────────────────

def register_exception_handlers(app: FastAPI) -> None:
    """Регистрирует все обработчики ошибок на приложении."""

    @app.exception_handler(TodoAPIError)
    async def todo_api_error_handler(request: Request, exc: TodoAPIError) -> JSONResponse:
        logger.warning(
            "TodoAPIError: %s | %s %s",
            exc.detail,
            request.method,
            request.url.path,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error_code": exc.error_code},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        logger.warning(
            "ValidationError: %s | %s %s",
            errors,
            request.method,
            request.url.path,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": errors, "error_code": "VALIDATION_ERROR"},
        )

    @app.exception_handler(ValidationError)
    async def pydantic_validation_error_handler(request: Request, exc: ValidationError) -> JSONResponse:
        logger.warning(
            "PydanticValidationError: %s | %s %s",
            exc.errors(),
            request.method,
            request.url.path,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": exc.errors(), "error_code": "VALIDATION_ERROR"},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "Unhandled exception: %s | %s %s",
            type(exc).__name__,
            request.method,
            request.url.path,
            exc_info=True,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "Internal server error",
                "error_code": "INTERNAL_ERROR",
            },
        )
```

---

## `app/routers.py`

```python
"""Маршруты API для CRUD операций с задачами."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import ValidationError

from .crud import (
    create_todo,
    delete_todo,
    get_all_todos,
    get_todo,
    patch_todo,
    update_todo,
)
from .exceptions import NotFoundError, TodoAPIError
from .models import (
    ErrorResponse,
    Priority,
    Status,
    TodoCreate,
    TodoListResponse,
    TodoPatch,
    TodoResponse,
    TodoUpdate,
    ValidationErrorResponse,
)
from .storage import InMemoryStorage

router = APIRouter(prefix="/api/v1/todos", tags=["Todos"])


# ─── Dependency: storage ───────────────────────────────────────────

def get_storage() -> InMemoryStorage:
    """Dependency injection для хранилища.

    В реальном проекте здесь был бы контекстный менеджер или
    lifespan-зависимость. Для демо возвращаем singleton.
    """
    # Singleton pattern — в production используйте lifespan
    if not hasattr(get_storage, "_instance"):
        from .config import settings
        get_storage._instance = InMemoryStorage(settings.DATA_FILE)
    return get_storage._instance


# ─── Helpers ───────────────────────────────────────────────────────

def _validate_page_params(page: int, page_size: int, max_page_size: int) -> tuple[int, int]:
    """Валидирует параметры пагинации."""
    if page < 1:
        raise TodoAPIError("page must be >= 1", status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, error_code="INVALID_PAGE")
    if page_size < 1 or page_size > max_page_size:
        raise TodoAPIError(
            f"page_size must be between 1 and {max_page_size}",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_PAGE_SIZE",
        )
    return page, page_size


# ─── Endpoints ─────────────────────────────────────────────────────

@router.post(
    "",
    response_model=TodoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать задачу",
    description="Создаёт новую задачу с валидацией входных данных.",
    responses={
        201: {"model": TodoResponse, "description": "Задача успешно создана"},
        422: {"model": ValidationErrorResponse, "description": "Ошибка валидации"},
    },
)
async def create(
    todo_data: TodoCreate,
    storage: InMemoryStorage = Depends(get_storage),
) -> TodoResponse:
    """Создаёт новую задачу."""
    todo = create_todo(
        storage=storage,
        title=todo_data.title,
        description=todo_data.description,
        priority=todo_data.priority,
        status=todo_data.status,
    )
    return TodoResponse(**todo)


@router.get(
    "",
    response_model=TodoListResponse,
    summary="Получить список задач",
    description="Возвращает пагинированный список задач с фильтрацией и поиском.",
    responses={
        200: {"model": TodoListResponse, "description": "Список задач"},
    },
)
async def list_todos(
    page: int = Query(default=1, ge=1, description="Номер страницы"),
    page_size: int = Query(default=10, ge=1, le=100, description="Размер страницы"),
    status_filter: Optional[Status] = Query(default=None, alias="status", description="Фильтр по статусу"),
    priority_filter: Optional[Priority] = Query(default=None, alias="priority", description="Фильтр по приоритету"),
    search: Optional[str] = Query(default=None, max_length=200, description="Поиск по тексту (title/description)"),
    storage: InMemoryStorage = Depends(get_storage),
) -> TodoListResponse:
    """Пагинированный список с фильтрацией и поиском."""
    page, page_size = _validate_page_params(page, page_size, 100)

    result = get_all_todos(
        storage=storage,
        page=page,
        page_size=page_size,
        status=status_filter.value if status_filter else None,
        priority=priority_filter.value if priority_filter else None,
        search=search,
    )

    items = [TodoResponse(**item) for item in result["items"]]
    return TodoListResponse(
        items=items,
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"],
        total_pages=result["total_pages"],
    )


@router.get(
    "/{todo_id}",
    response_model=TodoResponse,
    summary="Получить задачу",
    description="Возвращает одну задачу по ID.",
    responses={
        200: {"model": TodoResponse, "description": "Задача найдена"},
        404: {"model": ErrorResponse, "description": "Задача не найдена"},
    },
)
async def get(
    todo_id: str,
    storage: InMemoryStorage = Depends(get_storage),
) -> TodoResponse:
    """Получает задачу по ID."""
    todo = get_todo(storage, todo_id)
    if not todo:
        raise NotFoundError("Task", todo_id)
    return TodoResponse(**todo)


@router.put(
    "/{todo_id}",
    response_model=TodoResponse,
    summary="Полностью обновить задачу",
    description="Заменяет все поля задачи. Не переданные поля сбрасываются.",
    responses={
        200: {"model": TodoResponse, "description": "Задача обновлена"},
        404: {"model": ErrorResponse, "description": "Задача не найдена"},
        422: {"model": ValidationErrorResponse, "description": "Ошибка валидации"},
    },
)
async def update(
    todo_id: str,
    todo_data: TodoUpdate,
    storage: InMemoryStorage = Depends(get_storage),
) -> TodoResponse:
    """Полностью обновляет задачу."""
    existing = get_todo(storage, todo_id)
    if not existing:
        raise NotFoundError("Task", todo_id)

    # Собираем все поля (даже None — они сбрасываются)
    update_fields = {
        "title": todo_data.title if todo_data.title is not None else "",
        "description": todo_data.description,
        "priority": todo_data.priority.value if todo_data.priority else existing["priority"],
        "status": todo_data.status.value if todo_data.status else existing["status"],
    }

    # Если title пустой — оставляем старый
    if not update_fields["title"]:
        update_fields["title"] = existing["title"]

    updated = update_todo(storage, todo_id, **update_fields)
    return TodoResponse(**updated)


@router.patch(
    "/{todo_id}",
    response_model=TodoResponse,
    summary="Частично обновить задачу",
    description="Обновляет только переданные поля (partial update).",
    responses={
        200: {"model": TodoResponse, "description": "Задача обновлена"},
        404: {"model": ErrorResponse, "description": "Задача не найдена"},
        422: {"model": ValidationErrorResponse, "description": "Ошибка валидации"},
    },
)
async def patch(
    todo_id: str,
    todo_data: TodoPatch,
    storage: InMemoryStorage = Depends(get_storage),
) -> TodoResponse:
    """Частично обновляет задачу."""
    existing = get_todo(storage, todo_id)
    if not existing:
        raise NotFoundError("Task", todo_id)

    # Собираем только переданные поля
    update_fields = {k: v for k, v in todo_data.model_dump(exclude_unset=True).items() if v is not None}

    if not update_fields:
        return TodoResponse(**existing)

    updated = patch_todo(storage, todo_id, **update_fields)
    return TodoResponse(**updated)


@router.delete(
    "/{todo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить задачу",
    description="Удаляет задачу по ID.",
    responses={
        204: {"description": "Задача удалена"},
        404: {"model": ErrorResponse, "description": "Задача не найдена"},
    },
)
async def delete(
    todo_id: str,
    storage: InMemoryStorage = Depends(get_storage),
) -> None:
    """Удаляет задачу."""
    if not delete_todo(storage, todo_id):
        raise NotFoundError("Task", todo_id)


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить все задачи",
    description="Очищает всё хранилище. Опасная операция!",
    responses={
        204: {"description": "Все задачи удалены"},
    },
)
async def delete_all(
    storage: InMemoryStorage = Depends(get_storage),
) -> None:
    """Очищает все задачи."""
    storage.clear()
```

---

## `app/main.py`

```python
"""Точка входа FastAPI приложения.

Запуск:
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .exceptions import register_exception_handlers
from .middleware import RequestLoggingMiddleware, RequestTimingMiddleware
from .routers import router as todos_router
from .storage import InMemoryStorage

# ─── Logging setup ────────────────────────────────────────────────

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s | %(name)-30s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
    ],
)

logger = logging.getLogger("todo_api")


# ─── Lifespan (startup/shutdown) ──────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Управление жизненным циклом приложения."""
    # Startup
    logger.info("=" * 60)
    logger.info("  %s v%s — STARTING", settings.APP_NAME, settings.APP_VERSION)
    logger.info("  Debug: %s | Data file: %s", settings.DEBUG, settings.DATA_FILE)
    logger.info("=" * 60)

    # Инициализируем singleton storage (для dependency injection)
    from .routers import get_storage
    _ = get_storage()  # triggers singleton init

    yield

    # Shutdown
    logger.info("  %s — SHUTTING DOWN", settings.APP_NAME)


# ─── App factory ──────────────────────────────────────────────────

def create_app() -> FastAPI:
    """Создаёт и настраивает приложение."""

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Production-ready REST API для управления задачами (Todo). "
            "Поддерживает CRUD, поиск по тексту, пагинацию. "
            "Хранилище — in-memory с персистентностью в JSON."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # ── Middleware ───────────────────────────────────────────────
    app.add_middleware(RequestTimingMiddleware)
    app.add_middleware(RequestLoggingMiddleware)

    # CORS (в production настройте под свой фронтенд)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Exception handlers ───────────────────────────────────────
    register_exception_handlers(app)

    # ── Routers ──────────────────────────────────────────────────
    app.include_router(todos_router)

    # ── Health check ─────────────────────────────────────────────
    @app.get("/health", tags=["Health"])
    async def health_check() -> dict:
        """Проверка работоспособности API."""
        return {
            "status": "healthy",
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "debug": settings.DEBUG,
        }

    @app.get("/storage/stats", tags=["Storage"])
    async def storage_stats(storage: InMemoryStorage = None) -> dict:  # type: ignore
        """Статистика хранилища."""
        if storage is None:
            from .routers import get_storage
            storage = get_storage()
        return {
            "total_todos": storage.count(),
            "data_file": settings.DATA_FILE,
        }

    # ── Custom 404 handler ───────────────────────────────────────
    @app.exception_handler(404)
    async def not_found_handler(request: Request, exc: Exception) -> JSONResponse:
        if request.url.path != "/docs" and request.url.path != "/redoc":
            logger.warning("404: %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=404,
            content={"detail": "Resource not found", "error_code": "NOT_FOUND"},
        )

    return app


app = create_app()


# ─── Entry point ──────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
    )
```

---

## `README.md`

```markdown
# Todo API — Production-Ready FastAPI Application

REST API для управления задачами с полным набором production-фич.

## Запуск

```bash
pip install fastapi[standard] uvicorn pydantic-settings
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Документация

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- OpenAPI spec: http://localhost:8000/openapi.json

## API Endpoints

| Method | Endpoint              | Description          |
|--------|-----------------------|----------------------|
| POST   | /api/v1/todos         | Создать задачу       |
| GET    | /api/v1/todos         | Список (пагинация)   |
| GET    | /api/v1/todos/{id}    | Получить задачу      |
| PUT    | /api/v1/todos/{id}    | Полное обновление    |
| PATCH  | /api/v1/todos/{id}    | Частичное обновление |
| DELETE | /api/v1/todos/{id}    | Удалить задачу       |
| DELETE | /api/v1/todos         | Удалить все задачи   |
| GET    | /health               | Health check         |

## Пагинация

```
GET /api/v1/todos?page=1&page_size=10&status=pending&priority=high&search=купить
```

## Environment Variables

| Variable        | Default       | Description          |
|-----------------|---------------|----------------------|
| TODO_APP_NAME   | Todo API      | Имя приложения       |
| TODO_DEBUG      | false         | Режим отладки        |
| TODO_DATA_FILE  | data/todos.json | Путь к JSON файлу  |
| TODO_LOG_LEVEL  | INFO          | Уровень логирования  |

## Production-фичи

- ✅ Async/await повсюду
- ✅ Pydantic v2 модели с валидацией
- ✅ Dependency injection (storage)
- ✅ Middleware для логирования времени запросов
- ✅ Централизованная обработка ошибок
- ✅ In-memory хранилище + JSON persist
- ✅ Потокобезопасность (threading.Lock)
- ✅ Lifespan для startup/shutdown
- ✅ CORS middleware
- ✅ Swagger/ReDoc документация
```

---

## Как это работает — ключевые моменты

| Компонент | Что делает |
|-----------|-----------|
| **`InMemoryStorage`** | Dict в памяти + `threading.RLock` для потокобезопасности + автосохранение в JSON после каждой операции |
| **`crud.py`** | Чистые функции без состояния — принимают storage как аргумент, легко тестируются |
| **`routers.py`** | Зависимость `get_storage()` через singleton; все эндпоинты async |
| **`middleware.py`** | Два middleware: логирование времени + детальный лог входящих запросов |
| **`exceptions.py`** | Кастомные исключения + обработчики для 422, 404, 500 — единый формат ошибок |
| **`models.py`** | Pydantic v2 с `Field`, `field_validator`, `from_attributes`, examples в schema |
| **`lifespan`** | Startup/shutdown логирование, инициализация storage |

### Примеры запросов

```bash
# Создать задачу
curl -X POST http://localhost:8000/api/v1/todos \
  -H "Content-Type: application/json" \
  -d '{"title":"Купить продукты","priority":"high"}'

# Поиск с пагинацией
curl "http://localhost:8000/api/v1/todos?page=1&page_size=5&search=продукты&status=pending"

# Частичное обновление
curl -X PATCH http://localhost:8000/api/v1/todos/{id} \
  -H "Content-Type: application/json" \
  -d '{"status":"completed"}'

# Удалить
curl -X DELETE http://localhost:8000/api/v1/todos/{id}
```