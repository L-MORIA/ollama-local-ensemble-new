```python
import asyncio
from typing import List, Dict, Any, Type, Optional
import csv
from io import StringIO

class AsyncCSVParser:
    """
    Асинхронный парсер CSV-файлов с валидацией строк по переданной схеме типов колонок.
    
    :param schema: Словарь, где ключи — имена колонок, а значения — ожидаемые типы (например, {"id": int, "name": str}).
    :param encoding: Кодировка файла (по умолчанию 'utf-8').
    """
    
    def __init__(self, schema: Dict[str, Type], encoding: str = 'utf-8'):
        self.schema = schema
        self.encoding = encoding

    async def parse(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Асинхронно читает CSV-файл, валидирует строки и возвращает список словарей.
        
        :param file_path: Путь к CSV файлу.
        :return: Список валидированных строк в виде словарей.
        :raises ValueError: При ошибках кодировки или серьезных проблемах с форматом файла.
        """
        parsed_data = []

        try:
            # Асинхронное чтение содержимого файла
            async with aiofiles.open(file_path, mode='r', encoding=self.encoding) as f:
                content = await f.read()
            
            # Блокирующая операция парсинга CSV выполняется в отдельном потоке,
            # чтобы не блокировать event loop.
            parsed_data = await asyncio.to_thread(self._parse_and_validate_csv, content)
            
        except UnicodeDecodeError:
            raise ValueError(f"Ошибка кодировки: файл '{file_path}' не удалось декодировать с использованием '{self.encoding}'.")
        except FileNotFoundError:
            raise FileNotFoundError(f"Файл не найден: {file_path}")
            
        return parsed_data

    def _parse_and_validate_csv(self, content: str) -> List[Dict[str, Any]]:
        """
        Синхронный helper для парсинга CSV и валидации данных.
        Выполняется в отдельном потоке.
        """
        valid_rows = []
        csv_reader = csv.DictReader(StringIO(content))
        
        for row_num, row in enumerate(csv_reader, start=1):
            try:
                # Пропускаем полностью пустые строки (если они есть)
                if not any(row.values()):
                    continue
                
                validated_row = self._validate_and_convert_row(row)
                valid_rows.append(validated_row)
                
            except ValueError as e:
                # Обработка ошибок валидации типа или отсутствия колонок
                print(f"Предупреждение (строка {row_num}): {e}")
                continue
            except Exception as e:
                # Обработка прочих непредвиденных ошибок на уровне строки
                print(f"Ошибка (строка {row_num}): {e}")
                continue
                
        return valid_rows

    def _validate_and_convert_row(self, row: Dict[str, str]) -> Dict[str, Any]:
        """
        Валидирует одну строку CSV в соответствии со схемой и конвертирует типы.
        """
        result = {}
        
        # 1. Проверка наличия колонок
        for col_name in self.schema.keys():
            if col_name not in row:
                raise ValueError(f"Отсутствует обязательная колонка: '{col_name}'")

        # 2. Валидация и конвертация значений
        for col_name, expected_type in self.schema.items():
            raw_value = row[col_name]
            
            # Обработка пустых строк в колонке (если тип не str)
            if raw_value == "" and expected_type != str:
                raise ValueError(f"Пустое значение для колонки '{col_name}' (ожидается {expected_type.__name__})")

            result[col_name] = self._convert_value(raw_value, expected_type)
            
        return result

    def _convert_value(self, value: str, target_type: Type) -> Any:
        """
        Конвертирует строковое значение из CSV в целевой тип.
        """
        if not isinstance(value, str):
            return target_type(value)

        # Специальная обработка для boolean (CSV обычно содержит "true"/"false", "yes"/"no")
        if target_type is bool:
            normalized = value.strip().lower()
            if normalized in ('true', 'yes', '1'):
                return True
            elif normalized in ('false', 'no', '0'):
                return False
            else:
                raise ValueError(f"Не удалось конвертировать '{value}' в boolean")

        try:
            # Пытаемся конвертировать с помощью стандартного конструктора типа
            return target_type(value)
        except (ValueError, TypeError) as e:
            raise ValueError(f"Тип не совпадает: не удалось преобразовать '{value}' в {target_type.__name__}")

# Пример использования (для демонстрации)
async def main():
    # Создаем схему: id -> int, name -> str, active -> bool
    schema = {"id": int, "name": str, "active": bool}
    
    # Для работы нужен файл example.csv с содержимым:
    # id,name,active
    # 1,Alice,true
    # 2,Bob,false
    # invalid_data,Charlie,true
    
    parser = AsyncCSVParser(schema=schema)
    
    try:
        data = await parser.parse("example.csv")
        print("Успешно распарсенные данные:")
        for row in data:
            print(row)
    except Exception as e:
        print(f"Ошибка парсинга: {e}")

# Запуск примера
if __name__ == "__main__":
    # aiofiles должен быть установлен: pip install aiofiles
    import aiofiles 
    asyncio.run(main())
```

### Обратите внимание на реализацию:

1.  **Асинхронное чтение**: Использует `aiofiles` для асинхронного открытия и чтения файла, что предотвращает блокировку event loop.
2.  **Разделение потоков**: Парсинг CSV (операция CPU-bound) выполняется в отдельном потоке с помощью `asyncio.to_thread`, чтобы сохранить асинхронность всего процесса.
3.  **Валидация типов**:
    *   `_convert_value` обрабатывает стандартные типы (`int`, `float`) и специфичные для CSV (`bool`), которые часто представлены как строки "true"/"false" или "yes"/"no".
4.  **Обработка ошибок**:
    *   **Кодировка**: Ловит `UnicodeDecodeError` и преобразует в читаемое `ValueError`.
    *   **Отсутствие файла**: Ловит `FileNotFoundError`.
    *   **Типы данных**: Если значение не может быть конвертировано (например, "abc" -> int), парсер передает это как предупреждение, пропускает строку и продолжает обработку следующей строки.
    *   **Пустые строки**: Проверяются в `_parse_and_validate_csv`.
5.  **Type Hints**: Класс полностью аннотирован (`List`, `Dict`, `Any`, `Type`).

**Для запуска кода вам понадобится библиотека:**
```bash
pip install aiofiles
```