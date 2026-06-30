Создание такого приложения требует значительных усилий и нескольких файлов, поэтому я буду предоставить вам основу для начала работы. 

Для начала, убедитесь, что у вас установлены необходимые библиотеки:
```bash
pip install fastapi uvicorn pydantic python-multipart
```

Теперь создадим основной файл `main.py`:

```python
from typing import Optional, List
from fastapi import FastAPI, HTTPException, Depends, Query
from pydantic import BaseModel
import json
import time

app = FastAPI()

class Todo(BaseModel):
    id: int
    title: str
    description: str
    done: bool = False

class TodosStore:
    def __init__(self):
        self.tasks = []
        try:
            with open('db.json', 'r') as file:
                self.tasks = [Todo(**task) for task in json.load(file)]
        except (FileNotFoundError, json.JSONDecodeError):
            pass

    def save_to_file(self):
        with open('db.json', 'w') as file:
            json.dump([task.dict() for task in self.tasks], file, indent=4)

store = TodosStore()

@app.middleware("http")
async def add_process_time_header(request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    return response

@app.get("/todos", response_model=List[Todo])
def read_tasks(q: Optional[str] = Query(None, min_length=3, example="search text")):
    if q:
        results = [task for task in store.tasks if q.lower() in task.title.lower() or q.lower() in task.description.lower()]
        return results
    else:
        return store.tasks

@app.post("/todos", response_model=Todo, status_code=201)
def create_task(task: Todo):
    if any(task_.id == task.id for task_ in store.tasks):
        raise HTTPException(status_code=400, detail="Task with this id already exists")
    else:
        store.tasks.append(task)
        store.save_to_file()
        return task

@app.get("/todos/{id}", response_model=Todo)
def read_task(id: int):
    for task in store.tasks:
        if task.id == id:
            return task
    raise HTTPException(status_code=404, detail="Task not found")

@app.put("/todos/{id}", response_model=Todo)
def update_task(id: int, updated_task: Todo):
    for index, task in enumerate(store.tasks):
        if task.id == id:
            store.tasks[index] = updated_task
            store.save_to_file()
            return updated_task
    raise HTTPException(status_code=404, detail="Task not found")

@app.delete("/todos/{id}", status_code=204)
def delete_task(id: int):
    for index, task in enumerate(store.tasks):
        if task.id == id:
            del store.tasks[index]
            store.save_to_file()
            return
    raise HTTPException(status_code=404, detail="Task not found")
```

Чтобы запустить приложение, используйте следующую команду:
```bash
uvicorn main:app --reload
```

Это простой пример и не включает все ваши требования, но он должен дать вам хорошее начало. Настоящее production-ready приложение будет содержать дополнительную логику для обработки ошибок, а также более сложные механизмы хранения и поиска.
