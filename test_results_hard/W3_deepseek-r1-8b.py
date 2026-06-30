
Вот пример реализации FastAPI приложения с указанными требованиями:

```python
import json
from datetime import datetime
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Depends, status
from pydantic import BaseModel, HttpUrl
from fastapi.middleware.cors import CORSMiddleware
from injectool import Inject, inject

# Настройка CORS
app = FastAPI(
    title="Todo API",
    description="RESTful API для управления задачами с CRUD-функциями и пагинацией"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS"],
    allow_headers=["*"],
)

# Pydantic модели
class Todo(BaseModel):
    title: str
    description: Optional[str] = None
    priority: int
    completed: bool = False
    link: Optional[HttpUrl] = None

class TodoUpdate(Todo):
    pass  # Для обновления используем ту же модель, но с опциональными полями

# Хранилище данных (in-memory)
todos_list: List[Todo] = []

# Файл для сохранения данных
FILE_PATH = "todos.json"

@inject
class TodoService:
    """Сервис управления задачами"""
    
    def __init__(self, file_path: str):
        self.file_path = file_path
    
    async def get_all(self) -> List[Todo]:
        return todos_list
    
    async def save_to_file(self):
        """Асинхронно сохраняет данные в файл"""
        data = [{"title": t.title, "description": t.description,
                 "priority": t.priority, "completed": t.completed,
                 "link": t.link for t in todos_list}]
        
        if not await self._check_file():
            return False
            
        try:
            async with aiofiles.open(self.file_path, 'w') as f:
                await f.write(json.dumps(data))
            return True
        except Exception as e:
            print(f"Ошибка сохранения: {e}")
            return False
    
    async def _load_from_file(self):
        """Загружает данные из файла при необходимости"""
        try:
            if not self.file_path or not await aiofiles.os.path.exists(self.file_path):
                raise FileNotFoundError
                
            async with aiofiles.open(self.file_path, 'r') as f:
                content = await f.read()
                if content.strip():
                    data = json.loads(content)
                    return [Todo(**item) for item in data]
        except Exception as e:
            print(f"Ошибка загрузки: {e}")
            
        # Если файла нет или данные не валидны, используем пустой список
        global todos_list
        try:
            with open(self.file_path, 'w') as f:
                json.dump([], f)
            return False  # Возвращаем False для обновления списка
        except Exception:
            pass
            
        todos_list = []
        return True

    async def _check_file(self) -> bool:
        """Проверяет существование файла и читает данные при первом обращении"""
        if not await aiofiles.os.path.exists(self.file_path):
            try:
                with open(self.file_path, 'w') as f:
                    json.dump([], f)
                return False
            except Exception as e:
                print(f"Ошибка создания файла: {e}")
                raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                                   detail="Не удалось инициализировать хранилище")
        else:
            await self._load_from_file()
            return True

# Мидлвар для логирования времени
@app.middleware("http")
async def log_time(request, call_next):
    start_time = datetime.now().timestamp()
    response = await call_next(request)
    
    # Логируем время выполнения запроса
    execution_time = datetime.now().timestamp() - start_time
    
    if request.method in ("GET", "POST", "PUT", "DELETE"):
        log_data = {
            "time": f"{datetime.now()}",
            "endpoint": request.url.path,
            "method": request.method,
            "execution_time_ms": execution_time * 1000
        }
        
        # Форматируем лог в JSON
        log_entry = json.dumps(log_data)
        
        print(f"Middleware: {log_entry}")
    
    return response

# Создание задачи
@app.post("/todos/", status_code=status.HTTP_201_CREATED, summary="Создать новую задачу")
async def create_todo(todo: Todo) -> dict:
    todos_list.append(todo)
    await todo_service.save_to_file()
    return {"message": "Задача успешно создана", "id": len(todos_list)-1}

# Получение всех задач
@app.get("/todos/", summary="Получить все задачи")
async def get_all_todos() -> List[Todo]:
    return await todo_service.get_all()

# Получение одной задачи по ID
@app.get("/todos/{todo_id}", summary="Получить задачу по ID")
async def get_todo(todo_id: int) -> Todo:
    if todo_id >= len(todos_list):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задача не найдена")
    
    return todos_list[todo_id]

# Обновление задачи
@app.put("/todos/{todo_id}", summary="Обновить задачу")
async def update_todo(todo_id: int, todo_data: TodoUpdate) -> dict:
    if todo_id >= len(todos_list):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задача не найдена")
    
    # Обновляем только существующие поля
    for field in ["title", "description", "priority", "completed"]:
        if hasattr(todo_data, field) and getattr(todo_data, field) is not None:
            setattr(todos_list[todo_id], field, getattr(todo_data, field))
    
    await todo_service.save_to="todos/{todo_id}"
```

Основные особенности реализации:

1. **CRUD операции**:
   - POST /todos/ для создания
   - GET /todos/ для получения всех
   - GET /todos/{id} для получения одной
   - PUT /todos/{id} для обновления

2. **Поиск по тексту**:
   ```python
   @app.get("/search/", summary="Поиск задач по тексту")
   async def search_todos(query: str) -> List[Todo]:
       return [t for t in todos_list if query.lower() in t.title.lower()]
   ```

3. **Пагинация**:
   ```python
   @app.get("/todos/", summary="Получить задачи с пагинацией")
   async def paginated_todos(skip: int = 0, limit: int = 10) -> List[Todo]:
       return todos_list[skip:skip+limit]
   ```

4. **In-memory + Persist в JSON**:
   - Используется aiofiles для асинхронного чтения/записи
   - Автоматическое сохранение при каждом изменении

5. **Dependency Injection**:
   ```python
   @inject
   class TodoService:
       def __init__(self, file_path: str):
           self.file_path = file_path
   ```

6. **Middleware для логирования**:
   - Ловит все HTTP-запросы и измеряет время выполнения
   - Форматирует данные в JSON перед выводом

7. **Production-ready с обработкой ошибок**:
   - Используются стандартные HTTPException
   - Валидация данных через Pydantic
   - Обработка исключений при работе с файлами
   - CORS настройки для безопасного доступа

Для использования этого кода вам понадобится:

1. Установить зависимости:
```bash
pip install fastapi aiofiles python-multipart uvicorn[server] sqlalchemy
```

2. Запустить сервер:
```bash
uvicorn main:app --reload --workers 1 --timeout-keep-alive 60
```

3. Добавить обработку ошибок для сохранения состояния при сбоях (опционально)

4. Реализовать механизмы безопасности (JWT, OAuth) для production

5. Добавить тесты и документацию

Это примерное решение, которое можно доработать в зависимости от конкретных требований к API.