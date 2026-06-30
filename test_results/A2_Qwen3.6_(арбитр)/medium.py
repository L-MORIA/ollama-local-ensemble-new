Для реализации асинхронного парсера CSV с валидацией типов и обработкой ошибок потребуется библиотека `aiofiles` для неблокирующего ввода-вывода.

Ниже представлен полный код класса `AsyncCSVParser` с подробными комментариями, типизацией и примером использования.

### Зависимости
Убедитесь, что у вас установлена библиотека `aiofiles`:
```bash
pip install aiofiles
```

### Реализация кода

```python
import asyncio
import aiofiles
import csv
import io
from typing import Dict, List, Any, Type, Optional

class CSVValidationError(Exception):
    """Кастомное исключение для ошибок валидации данных."""
    pass

class AsyncCSVParser:
    """
    Асинхронный парсер CSV-файлов с валидацией по схеме.
    
    Args:
        schema (Dict[str, Type]): Словарь, где ключ — имя колонки, 
                                  а значение — ожидаемый тип данных (int, str, float и т.д.).
    """
    def __init__(self, schema: Dict[str, Type]):
        self.schema = schema

    async def parse(self, filepath: str) -> List[Dict[str, Any]]:
        """
        Асинхронно читает файл, валидирует строки и возвращает список словарей.
        
        Args:
            filepath (str): Путь к CSV-файлу.
            
        Returns:
            List[Dict[str, Any]]: Список валидированных словарей.
            
        Raises:
            FileNotFoundError: Если файл не найден.
            ValueError: При ошибке кодировки или критических ошибках чтения.
            CSVValidationError: При несоответствии типов данных или пустых обязательных полях.
        """
        
        # 1. Асинхронное чтение файла
        try:
            async with aiofiles.open(filepath, mode='r', encoding='utf-8') as f:
                content = await f.read()
        except FileNotFoundError:
            raise FileNotFoundError(f"Файл не найден: {filepath}")
        except UnicodeDecodeError as e:
            # Обработка ошибок кодировки
            raise ValueError(f"Ошибка декодирования (ожидается UTF-8): {e}")

        # 2. Парсинг CSV с помощью стандартной библиотеки csv
        # io.StringIO позволяет использовать строку как файловый объект для csv.DictReader
        text_file = io.StringIO(content)
        reader = csv.DictReader(text_file)

        results: List[Dict[str, Any]] = []
        
        # 3. Обход строк и валидация
        for row_num, row in enumerate(reader, start=2): # start=2, т.к. строка 1 — заголовок
            
            # --- Обработка пустых строк ---
            # Если строка пустая или содержит только None/пустые строки, пропускаем её
            if not row:
                continue
            
            is_empty_row = all(
                v is None or str(v).strip() == '' 
                for v in row.values()
            )
            if is_empty_row:
                # Можно добавить логирование предупреждения здесь
                continue

            validated_row: Dict[str, Any] = {}
            
            # --- Валидация по схеме ---
            for col_name, expected_type in self.schema.items():
                raw_value = row.get(col_name)

                # Проверка на отсутствие колонки в CSV или пустое значение
                if raw_value is None:
                    raise CSVValidationError(
                        f"Строка {row_num}: Отсутствует обязательное поле '{col_name}' или оно пустое."
                    )

                try:
                    # Попытка конвертации типа
                    converted_value = expected_type(raw_value)
                    validated_row[col_name] = converted_value
                except (ValueError, TypeError) as e:
                    raise CSVValidationError(
                        f"Строка {row_num}, колонка '{col_name}': "
                        f"Ожидался тип {expected_type.__name__}, получен '{raw_value}' ({type(raw_value).__name__}). "
                        f"Ошибка: {e}"
                    )
            
            results.append(validated_row)

        return results

# --- Пример использования ---

async def main():
    # Схема валидации: id должен быть int, name - str, price - float
    SCHEMA = {
        "id": int,
        "name": str,
        "price": float
    }

    parser = AsyncCSVParser(schema=SCHEMA)

    try:
        # Предполагаем, что файл data.csv существует и имеет правильную структуру
        data = await parser.parse("data.csv")
        print(f"Успешно прочитано {len(data)} строк.")
        for row in data:
            print(row)
            
    except FileNotFoundError as e:
        print(f"Ошибка файла: {e}")
    except ValueError as e:
        print(f"Ошибка кодировки или чтения: {e}")
    except CSVValidationError as e:
        print(f"Ошибка валидации данных: {e}")

if __name__ == "__main__":
    asyncio.run(main())
```

### Ключевые особенности реализации:

1.  **Асинхронный ввод-вывод:** Используется `aiofiles` для чтения файла без блокировки event loop.
2.  **Валидация типов:** Внутри цикла происходит попытка приведения типа (`int()`, `float()` и т.д.). Если тип не совпадает, генерируется `CSVValidationError`.
3.  **Обработка пустых строк:** Проверяется, содержит ли строка только пустые значения или `None`. Такие строки игнорируются (можно изменить логику на выброс исключения, если требуется строгий режим).
4.  **Кодировка:** Блок `try-except` перехватывает `UnicodeDecodeError`, возникающий при попытке открыть файл с неверной кодировкой (например, Windows-1251 вместо UTF-8).
5.  **Типизация:** Использованы `typing.Dict`, `List`, `Type` для строгой типизации интерфейса класса.