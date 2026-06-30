Давайте разбирать это на части.

1. Установите необходимые библиотеки:
```bash
pip install fastapi uvicorn pydantic python-multipart aiofiles
```
2. Создайте файл `main.py` и добавьте следующий код:
```python
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel
import json

app = FastAPI()

class Todo(BaseModel):
    id: int
    text: str
    completed: bool = False

class UpdateTodo(BaseModel):
    text: Optional[str] = None
    completed: Optional[bool] = None

todos = []

@app.on_event("startup")
async def startup_event():
    global todos
    try:
        with open('todos.json', 'r') as f:
            todos = json.load(f)
    except FileNotFoundError:
        pass

@app.on_event("shutdown")
def shutdown_event():
    with open('todos.json', 'w') as f:
        json.dump(todos, f)
```
3. Добавьте методы CRUD:
```python
@app.post("/todo/", response_model=Todo)
async def create_todo(todo: Todo):
    todos.append(todo.dict())
    return todo

@app.get("/todo/{id}", response_model=Todo)
async def read_todo(id: int):
    for todo in todos:
        if todo["id"] == id:
            return todo
    raise HTTPException(status_code=404, detail="Todo not found")

@app.put("/todo/{id}", response_model=Todo)
async def update_todo(id: int, todo_update: UpdateTodo):
    for todo in todos:
        if todo["id"] == id:
            todo.update(todo_update.dict(exclude_unset=True))
            return todo
    raise HTTPException(status_code=404, detail="Todo not found")

@app.delete("/todo/{id}", response_model=Todo)
async def delete_todo(id: int):
    for i in range(len(todos)):
        if todos[i]["id"] == id:
            return todos.pop(i)
    raise HTTPException(status_code=404, detail="Todo not found")
```
4. Добавьте поиск и пагинацию:
```python
@app.get("/todos/", response_model=List[Todo])
async def read_all_todos(skip: int = 0, limit: int = 10):
    return todos[skip : skip + limit]

@app.get("/search/{text}", response_model=List[Todo])
async def search_todos(text: str):
    results = [todo for todo in todos if text in todo["text"]]
    return results
```
5. Добавьте middleware для логирования времени запросов:
```python
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
import time

class AddProcessTimeHeaderMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        start_time = time.time()
        response = await call_next(request)
        process_time = time.time() - start_time
        response.headers["X-Process-Time"] = str(process_time)
        return response

middleware = [
    Middleware(AddProcessTimeHeaderMiddleware)
]

app = FastAPI(middleware=middleware)
```
6. Запустите приложение:
```bash
uvicorn main:app --reload
```

Этот код создает базовое REST API для управления задачами (Todo). Он использует in-memory хранилище, Pydantic модели и async/await синтаксис. Обратите внимание, что этот код не включает обработку ошибок, такой как обработка конкретных типов ошибок или возврат соответствующих HTTP статус-кодов. Для production-ready приложений вам нужно добавить это.
