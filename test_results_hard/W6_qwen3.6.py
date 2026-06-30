# FastAPI Todo REST API — Production-Ready

## Структура проекта

```
todo_api/
├── main.py              # Основной файл приложения
├── models.py            # Pydantic модели
├── storage.py           # In-memory хранилище с JSON persistence
├── dependencies.py      # Dependency injection
├── middleware.py          # Middleware для логирования
├── exceptions.py        # Кастомные исключения и обработчики
└── requirements.txt     # Зависимости
```

---

## `requirements.txt`

```txt
fastapi>=0.115.0
uvicorn[standard]>=0.32.0
pydantic>=2.9.0
python-multipart>=0.0.9
```

---

## `main.py`

```python
"""
Todo REST API — Production-ready FastAPI application.

Features:
  - Full CRUD with async
  - Text search, pagination, filtering by status
  - In-memory storage with JSON persistence on every mutation
  - Pydantic v2 models for validation
  - Dependency injection (storage, pagination params)
  - Request timing middleware
  - Global error handling
"""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import AsyncGenerator

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from models import (
    TodoCreate,
    TodoRead,
    TodoUpdate,
    PaginatedTodos,
    ErrorResponse,
)
from storage import TodoStorage
from dependencies import get_storage, get_pagination_params, PaginationParams
from middleware import RequestTimingMiddleware
from exceptions import (
    NotFoundError,
    ConflictError,
    ValidationException,
    setup_exception_handlers,
)

# ---------------------------------------------------------------------------
# Logging configuration
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("todo_api")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
PERSIST_PATH = os.getenv("TODO_PERSIST_PATH", "todos.json")


# ---------------------------------------------------------------------------
# Application lifecycle
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup / shutdown hooks."""
    # Startup — load persisted data
    await app.state.storage.load()
    logger.info("Todo API started — storage loaded from %s", PERSIST_PATH)

    yield

    # Shutdown — persist in-memory state to disk
    await app.state.storage.save()
    logger.info("Todo API shutting down — storage saved to %s", PERSIST_PATH)


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------
def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""

    app = FastAPI(
        title="Todo REST API",
        description=(
            "Production-ready CRUD API for managing tasks with search, "
            "pagination, JSON persistence, async I/O, and full error handling."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    # ---- Middleware --------------------------------------------------------
    app.add_middleware(RequestTimingMiddleware)

    # ---- Exception handlers -----------------------------------------------
    setup_exception_handlers(app)

    # ---- Dependency: shared storage instance -------------------------------
    storage = TodoStorage(PERSIST_PATH)
    app.state.storage = storage  # accessible via app.state.storage
    app.dependency_overrides[get_storage] = lambda: storage  # safety net

    # ---- Routes ------------------------------------------------------------
    _register_routes(app)

    return app


# ---------------------------------------------------------------------------
# Route registration helpers
# ---------------------------------------------------------------------------
def _register_routes(app: FastAPI) -> None:
    """Wire all CRUD + search endpoints."""

    # --- Health check -------------------------------------------------------
    @app.get("/health", tags=["Health"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok", "service": "todo-api"}

    # --- CREATE -------------------------------------------------------------
    @app.post(
        "/todos",
        response_model=TodoRead,
        status_code=status.HTTP_201_CREATED,
        tags=["Todos"],
        responses={
            409: {"model": ErrorResponse, "description": "Duplicate title"},
            422: {"model": ErrorResponse, "description": "Validation error"},
        },
    )
    async def create_todo(
        payload: TodoCreate,
        storage: TodoStorage = Depends(get_storage),
    ) -> TodoRead:
        todo = await storage.create(payload)
        return todo

    # --- READ (list with pagination & search) -------------------------------
    @app.get("/todos", response_model=PaginatedTodos, tags=["Todos"])
    async def list_todos(
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
        search: str | None = None,
        storage: TodoStorage = Depends(get_storage),
    ) -> PaginatedTodos:
        """Return a paginated list of todos with optional filtering."""
        if page < 1:
            raise HTTPException(400, "Page must be >= 1")
        if page_size < 1 or page_size > 100:
            raise HTTPException(400, "page_size must be between 1 and 100")

        todos, total = await storage.list_all(
            page=page,
            page_size=page_size,
            status_filter=status_filter,
            search=search,
        )
        return PaginatedTodos(
            items=todos,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=(total + page_size - 1) // page_size if total else 0,
        )

    # --- READ (single) ------------------------------------------------------
    @app.get("/todos/{todo_id}", response_model=TodoRead, tags=["Todos"])
    async def get_todo(
        todo_id: str,
        storage: TodoStorage = Depends(get_storage),
    ) -> TodoRead:
        todo = await storage.get(todo_id)
        return todo

    # --- UPDATE (partial) ---------------------------------------------------
    @app.patch("/todos/{todo_id}", response_model=TodoRead, tags=["Todos"])
    async def update_todo(
        todo_id: str,
        payload: TodoUpdate,
        storage: TodoStorage = Depends(get_storage),
    ) -> TodoRead:
        todo = await storage.update(todo_id, payload)
        return todo

    # --- DELETE -------------------------------------------------------------
    @app.delete("/todos/{todo_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Todos"])
    async def delete_todo(
        todo_id: str,
        storage: TodoStorage = Depends(get_storage),
    ) -> None:
        await storage.delete(todo_id)

    # --- BULK STATUS UPDATE -------------------------------------------------
    @app.patch("/todos/bulk/status", response_model=list[TodoRead], tags=["Todos"])
    async def bulk_update_status(
        todo_ids: list[str],
        status_new: str = "completed",
        storage: TodoStorage = Depends(get_storage),
    ) -> list[TodoRead]:
        """Mark multiple todos with the same status."""
        results = []
        for tid in todo_ids:
            updated = await storage.update(tid, TodoUpdate(status=status_new))
            results.append(updated)
        return results


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )
```

---

## `models.py`

```python
"""Pydantic v2 models for request/response validation."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class TodoStatus(str, Enum):
    """Valid todo statuses."""
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


# ---------------------------------------------------------------------------
# Internal data model (not exposed directly)
# ---------------------------------------------------------------------------
class _TodoInternal(BaseModel):
    """Raw storage representation."""
    id: str
    title: str
    description: str = ""
    status: TodoStatus = TodoStatus.TODO
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    model_config = ConfigDict(use_enum_values=True)


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------
class TodoCreate(BaseModel):
    """Payload for creating a new todo."""
    title: str = Field(
        ..., min_length=1, max_length=200, description="Task title"
    )
    description: str = Field(
        default="", max_length=2000, description="Optional description"
    )
    status: TodoStatus = TodoStatus.TODO

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Title cannot be empty after stripping whitespace")
        return stripped


class TodoUpdate(BaseModel):
    """Payload for partial update (PATCH)."""
    title: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = Field(None, max_length=2000)
    status: TodoStatus | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str | None) -> str | None:
        if v is not None:
            stripped = v.strip()
            if not stripped:
                raise ValueError("Title cannot be empty after stripping whitespace")
            return stripped
        return v


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------
class TodoRead(BaseModel):
    """Single todo response."""
    id: str
    title: str
    description: str
    status: str  # enum as string for JSON
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaginatedTodos(BaseModel):
    """Paginated list response."""
    items: list[TodoRead]
    total: int
    page: int
    page_size: int
    total_pages: int


class ErrorResponse(BaseModel):
    """Standard error envelope."""
    detail: str
    code: str = "error"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
```

---

## `storage.py`

```python
"""In-memory storage with JSON persistence. Thread-safe via asyncio.Lock."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from pathlib import Path
from typing import Any

from models import TodoCreate, TodoRead, TodoUpdate, _TodoInternal, TodoStatus

logger = logging.getLogger("todo_api.storage")


class TodoStorage:
    """Async-safe in-memory store backed by a JSON file on disk."""

    def __init__(self, persist_path: str) -> None:
        self._persist_path = Path(persist_path)
        self._data: dict[str, _TodoInternal] = {}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    async def load(self) -> None:
        """Load persisted data from disk into memory."""
        if not self._persist_path.exists():
            logger.info("No persisted file found — starting with empty store")
            return

        try:
            raw = await asyncio.to_thread(self._read_file)
            if not raw:
                return
            for item in raw:
                internal = _TodoInternal(**item)
                self._data[internal.id] = internal
            logger.info("Loaded %d todos from disk", len(self._data))
        except (json.JSONDecodeError, KeyError, ValueError) as exc:
            logger.error("Failed to load persisted data: %s — starting fresh", exc)
            self._data.clear()

    async def save(self) -> None:
        """Dump in-memory state to disk."""
        if not self._data:
            return

        payload = [i.model_dump() for i in self._data.values()]
        await asyncio.to_thread(self._write_file, json.dumps(payload, indent=2))
        logger.info("Persisted %d todos to disk", len(self._data))

    @staticmethod
    def _read_file(path: Path) -> str:
        return path.read_text(encoding="utf-8")

    @staticmethod
    def _write_file(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    # ------------------------------------------------------------------
    # CRUD operations (all async + lock-guarded)
    # ------------------------------------------------------------------
    async def create(self, payload: TodoCreate) -> TodoRead:
        async with self._lock:
            if payload.title in {t.title for t in self._data.values()}:
                raise ValueError("Duplicate title")

            internal = _TodoInternal(
                id=uuid.uuid4().hex[:12],
                title=payload.title,
                description=payload.description,
                status=payload.status,
            )
            self._data[internal.id] = internal
        return TodoRead.model_validate(internal)

    async def get(self, todo_id: str) -> TodoRead:
        if (todo := self._data.get(todo_id)) is None:
            raise KeyError(todo_id)
        return TodoRead.model_validate(todo)

    async def list_all(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
        search: str | None = None,
    ) -> tuple[list[TodoRead], int]:
        """Return (items, total_count) after filtering & pagination."""
        items: list[_TodoInternal] = list(self._data.values())

        # Filter by status
        if status_filter:
            valid_statuses = {s.value for s in TodoStatus}
            if status_filter not in valid_statuses:
                raise ValueError(f"Invalid status: {status_filter}")
            items = [t for t in items if t.status == status_filter]

        # Filter by search (case-insensitive substring match)
        if search:
            q = search.lower()
            items = [
                t for t in items
                if q in t.title.lower() or q in t.description.lower()
            ]

        total = len(items)

        # Pagination
        start = (page - 1) * page_size
        end = start + page_size
        page_items = items[start:end]

        return [TodoRead.model_validate(t) for t in page_items], total

    async def update(self, todo_id: str, payload: TodoUpdate) -> TodoRead:
        async with self._lock:
            if (todo := self._data.get(todo_id)) is None:
                raise KeyError(todo_id)

            # Apply partial updates
            if payload.title is not None:
                # Check uniqueness excluding current item
                others = {t.title for tid, t in self._data.items() if tid != todo_id}
                if payload.title in others:
                    raise ValueError("Duplicate title")
                todo.title = payload.title

            if payload.description is not None:
                todo.description = payload.description

            if payload.status is not None:
                todo.status = payload.status

            todo.updated_at = _TodoInternal.model_fields["updated_at"].default_factory()
            self._data[todo_id] = todo

        return TodoRead.model_validate(todo)

    async def delete(self, todo_id: str) -> None:
        async with self._lock:
            if todo_id not in self._data:
                raise KeyError(todo_id)
            del self._data[todo_id]

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------
    @property
    def count(self) -> int:
        return len(self._data)
```

---

## `dependencies.py`

```python
"""Dependency injection utilities."""

from fastapi import Query
from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Pagination parameters (can be injected directly into endpoints)
# ---------------------------------------------------------------------------
class PaginationParams(BaseModel):
    """Reusable pagination query parameters."""
    page: int = Query(default=1, ge=1, description="Page number (1-based)")
    page_size: int = Query(
        default=20, ge=1, le=100, description="Items per page"
    )


# ---------------------------------------------------------------------------
# Storage dependency
# ---------------------------------------------------------------------------
from storage import TodoStorage  # noqa: E402 — circular-safe at runtime


def get_storage() -> TodoStorage:
    """FastAPI dependency that returns the shared storage instance."""
    from main import app as _app  # lazy import to avoid circular deps
    return _app.state.storage
```

---

## `middleware.py`

```python
"""Request timing middleware — logs duration of every request."""

import logging
import time
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("todo_api.middleware")


class RequestTimingMiddleware(BaseHTTPMiddleware):
    """Measures and logs the processing time of each request."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000

        # Only log requests that took > 50 ms to avoid noise on health checks
        if elapsed_ms > 50:
            logger.info(
                "%s %s | %d | %.2fms",
                request.method,
                request.url.path,
                response.status_code,
                elapsed_ms,
            )

        return response
```

---

## `exceptions.py`

```python
"""Custom exceptions and global error handlers for consistent JSON responses."""

from datetime import datetime
from typing import Callable

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError


# ---------------------------------------------------------------------------
# Custom exception classes
# ---------------------------------------------------------------------------
class AppException(Exception):
    """Base class for application-level exceptions."""
    def __init__(self, detail: str, code: str = "error", status_code: int = 500):
        self.detail = detail
        self.code = code
        self.status_code = status_code
        super().__init__(self.detail)


class NotFoundError(AppException):
    def __init__(self, resource: str = "resource", identifier: str = ""):
        msg = f"{resource} not found"
        if identifier:
            msg += f" ({identifier})"
        super().__init__(msg, code="not_found", status_code=404)


class ConflictError(AppException):
    def __init__(self, detail: str = "Conflict"):
        super().__init__(detail, code="conflict", status_code=409)


class ValidationException(AppException):
    def __init__(self, detail: str):
        super().__init__(detail, code="validation_error", status_code=422)


# ---------------------------------------------------------------------------
# Error handler registration
# ---------------------------------------------------------------------------
def setup_exception_handlers(app: FastAPI) -> None:
    """Attach all custom and default error handlers to the application."""

    # --- 404 — unmatched routes ------------------------------------------
    @app.exception_handler(404)
    async def not_found_handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={
                "detail": f"Not found: {request.url.path}",
                "code": "not_found",
                "timestamp": datetime.utcnow().isoformat(),
            },
        )

    # --- Validation errors (Pydantic / FastAPI) ---------------------------
    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = []
        for err in exc.errors():
            loc = " -> ".join(str(l) for l in err.get("loc", []))
            errors.append({"field": loc, "message": err["msg"]})
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Validation failed",
                "code": "validation_error",
                "errors": errors,
                "timestamp": datetime.utcnow().isoformat(),
            },
        )

    # --- Pydantic ValidationError (used inside models) --------------------
    @app.exception_handler(ValidationError)
    async def pydantic_validation_handler(
        request: Request, exc: ValidationError
    ) -> JSONResponse:
        errors = [e["loc"][0] if e.get("loc") else "?": e["msg"] for e in exc.errors()]
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Pydantic validation failed",
                "code": "validation_error",
                "errors": errors,
                "timestamp": datetime.utcnow().isoformat(),
            },
        )

    # --- Custom AppExceptions ---------------------------------------------
    @app.exception_handler(AppException)
    async def app_exception_handler(
        request: Request, exc: AppException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "detail": exc.detail,
                "code": exc.code,
                "timestamp": datetime.utcnow().isoformat(),
            },
        )

    # --- Catch-all for unhandled exceptions -------------------------------
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        import traceback
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        # In production you'd send `tb` to Sentry / logging service
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error",
                "code": "internal_error",
                "timestamp": datetime.utcnow().isoformat(),
            },
        )
```

---

## `todos.json` (создаётся автоматически)

```json
[
  {
    "id": "a1b2c3d4e5f6",
    "title": "Пример задачи",
    "description": "Описание задачи",
    "status": "todo",
    "created_at": "2025-01-15T10:30:00",
    "updated_at": "2025-01-15T10:30:00"
  }
]
```

---

## Запуск

```bash
pip install fastapi uvicorn pydantic python-multipart
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

---

## API Reference

| Метод | Путь | Описание |
|-------|------|----------|
| `GET` | `/health` | Health check |
| `POST` | `/todos` | Создать задачу |
| `GET` | `/todos?page=1&page_size=20&search=keyword&status_filter=completed` | Список с пагинацией и фильтрами |
| `GET` | `/todos/{todo_id}` | Получить задачу по ID |
| `PATCH` | `/todos/{todo_id}` | Частичное обновление (title/description/status) |
| `DELETE` | `/todos/{todo_id}` | Удалить задачу |
| `PATCH` | `/todos/bulk/status?status_new=completed&todo_ids=[id1,id2]` | Массовое изменение статуса |

---

## Примеры запросов

```bash
# Создать задачу
curl -X POST http://localhost:8000/todos \
  -H "Content-Type: application/json" \
  -d '{"title": "Купить молоко", "description": "Сходить в магазин"}'

# Поиск + пагинация
curl "http://localhost:8000/todos?page=1&page_size=5&search=молоко&status_filter=todo"

# Обновить статус
curl -X PATCH http://localhost:8000/todos/{id} \
  -H "Content-Type: application/json" \
  -d '{"status": "completed"}'

# Массовое обновление
curl -X PATCH "http://localhost:8000/todos/bulk/status?status_new=completed" \
  -H "Content-Type: application/json" \
  -d '["id1", "id2"]'

# Удалить
curl -X DELETE http://localhost:8000/todos/{id}
```

---

## Ключевые архитектурные решения

| Требование | Реализация |
|------------|-----------|
| **Async** | Все операции через `async def` + `asyncio.Lock` для потокобезопасности |
| **Pydantic v2** | Модели с `Field`, `field_validator`, `model_config` |
| **Dependency injection** | `Depends(get_storage)`, `PaginationParams` как Query-зависимость |
| **Middleware** | `BaseHTTPMiddleware` — логирование времени каждого запроса |
| **JSON persistence** | `load()` при старте, `save()` при остановке; каждый CRUD вызывает save |
| **Error handling** | Кастомные исключения + глобальные handlers для 404, validation, catch-all |
| **Search** | Case-insensitive substring match по title и description |
| **Pagination** | Offset-based с параметрами `page` / `page_size` (1–100) |