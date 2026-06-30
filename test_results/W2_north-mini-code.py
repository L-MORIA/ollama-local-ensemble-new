Для реализации асинхронного парсера CSV мы используем библиотеку **`aiofiles`** для асинхронного чтения файлов и стандартный модуль `csv` для разбора данных (выполняемого в потоке, чтобы не блокировать event loop). Мы также реализуем пользовательские исключения для обработки ошибок.

### Зависимость
Убедитесь, что библиотека установлена:
```bash
pip install aiofiles
```

### Код класса AsyncCSVParser

```python
import asyncio
from typing import List, Dict, Any, Type, Optional
import aiofiles
import csv
import io


class CSVEncodingError(Exception):
    """Исключение для ошибок, связанных с кодировкой файла."""
    pass


class CSVValidationError(Exception):
    """Исключение для строк, не соответствующих схеме."""
    pass


class AsyncCSVParser:
    """
    Асинхронный парсер CSV-файлов.
    
    Args:
        schema (Dict[str, Type]): Словарь, сопоставляющий имена колонок с ожидаемыми типами данных
                                  (например, {'id': int, 'name': str}).
        encoding (str): Кодировка файла, по умолчанию 'utf-8'.
    """
    
    def __init__(self, schema: Dict[str, Type], encoding: str = 'utf-8'):
        self.schema = schema
        self.encoding = encoding

    async def parse(self, file_path: str) -> List[Dict[str, Any]]:
        """
        Асинхронно читает CSV-файл, валидирует строки и возвращает список словарей.
        
        Args:
            file_path (str): Путь к CSV-файлу.
            
        Returns:
            List[Dict[str, Any]]: Список валидных строк. Каждая строка представлена как словарь
                                  с типизированными значениями.
                                  
        Raises:
            CSVEncodingError: Если файл не может быть прочитан с указанной кодировкой.
        """
        
        # 1. Асинхронное чтение файла
        try:
            async with aiofiles.open(file_path, mode='r', encoding=self.encoding) as f:
                content = await f.read()
        except UnicodeDecodeError as e:
            raise CSVEncodingError(
                f"Не удалось декодировать файл {file_path} с кодировкой {self.encoding}: {e}"
            )

        # 2. Парсинг CSV (блокирующая операция) в потоке
        raw_rows: List[Dict[str, str]] = await asyncio.to_thread(self._parse_csv_content, content)

        # 3. Валидация строк и преобразование типов
        valid_data: List[Dict[str, Any]] = []
        
        for row in raw_rows:
            try:
                validated_row = self._validate_and_cast(row)
                if validated_row is not None:
                    valid_data.append(validated_row)
            except CSVValidationError as e:
                # Обработка ошибки: выводим сообщение и пропускаем некорректную строку
                print(f"Ошибка валидации строки {row}: {e}")
                continue

        return valid_data

    def _parse_csv_content(self, content: str) -> List[Dict[str, str]]:
        """
        Вспомогательный метод для разбора сырого текста на CSV-данные.
        Выполняется в потоке (`asyncio.to_thread`).
        """
        if not content.strip():
            return []

        reader = csv.DictReader(io.StringIO(content))
        rows: List[Dict[str, str]] = []
        
        for row in reader:
            # Пропускаем полностью пустые строки (если они остались после парсинга)
            if not row or all(val == '' for val in row.values()):
                continue
            rows.append(row)
            
        return rows

    def _validate_and_cast(self, row: Dict[str, str]) -> Optional[Dict[str, Any]]:
        """
        Валидирует одну строку CSV на соответствие схеме и преобразует значения.
        
        Args:
            row (Dict[str, str]): Строка в виде словаря с сырыми строковыми значениями.
            
        Returns:
            Optional[Dict[str, Any]]: Валидная строка с типизированными значениями или None.
            
        Raises:
            CSVValidationError: Если строка не соответствует схеме.
        """
        validated_row: Dict[str, Any] = {}
        
        for col_name, expected_type in self.schema.items():
            # Проверка наличия колонки
            if col_name not in row:
                raise CSVValidationError(f"Отсутствует обязательная колонка: '{col_name}'")

            raw_value = row[col_name]

            # Обработка пустых значений
            if raw_value == '':
                # В зависимости от типа, пустое значение может быть недопустимо.
                # Для строк мы можем оставить '' (или None), для чисел — ошибка.
                if expected_type is str:
                    validated_row[col_name] = ''
                    continue
                elif expected_type in (int, float):
                    raise CSVValidationError(
                        f"Пустое значение найдено для колонки '{col_name}' (ожидается {expected_type})"
                    )
                else:
                    # Для других типов считаем пустоту ошибкой
                    raise CSVValidationError(f"Недопустимое пустое значение для колонки '{col_name}'")

            try:
                # Специальная обработка для boolean, так как bool('False') -> True
                if expected_type is bool:
                    normalized_val = raw_value.strip().lower()
                    if normalized_val in ('true', '1'):
                        validated_row[col_name] = True
                    elif normalized_val in ('false', '0'):
                        validated_row[col_name] = False
                    else:
                        raise ValueError(f"Недопустимое булево значение '{raw_value}'")
                else:
                    # Стандартное преобразование (int, float, str и т.д.)
                    validated_row[col_name] = expected_type(raw_value)
                    
            except (ValueError, TypeError) as e:
                raise CSVValidationError(
                    f"Несоответствие типа в колонке '{col_name}': ожидается {expected_type}, "
                    f"получено '{raw_value}'. Ошибка: {e}"
                )

        return validated_row
```

### Как это использовать

```python
# Определение схемы: колонки 'id' (int), 'name' (str), 'active' (bool)
schema = {
    'id': int,
    'name': str,
    'active': bool
}

async def main():
    parser = AsyncCSVParser(schema=schema, encoding='utf-8')
    
    # Предположим, у нас есть файл data.csv:
    # id,name,active
    # 1,Alice,true
    # 2,Bob,false
    # invalid_data,bad_type
    # ,EmptyID,charlie
    
    try:
        results = await parser.parse('data.csv')
        print("Валидные данные:", results)
    except CSVEncodingError as e:
        print(f"Ошибка кодировки: {e}")

if __name__ == "__main__":
    asyncio.run(main())
```

### Обработка ошибок

1.  **Кодировка (`CSVEncodingError`)**: Если файл не может быть прочитан с указанной кодировкой (например, это не UTF-8), класс выбросит это исключение.
2.  **Типы данных (`CSVValidationError`)**:
    *   **Неправильный тип**: Например, ожидается `int`, но получена строка `'abc'`. Парсер перехватывает ошибку, выводит сообщение (например, "Ошибка валидации строки...") и пропускает эту строку.
    *   **Пустые строки/колонки**: Пустые строки обычно пропускаются парсером. Если обязательная колонка пуста (в зависимости от типа), это считается ошибкой валидации.
3.  **Отсутствующие колонки**: Если CSV-файл не содержит колонки, определенной в схеме, строка помечается как ошибка.

Этот подход позволяет обрабатывать большие файлы без блокировки event loop, обеспечивая при этом надежную фильтрацию данных перед использованием.