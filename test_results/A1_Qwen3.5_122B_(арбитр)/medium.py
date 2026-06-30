```python
import asyncio
import csv
from typing import List, Dict, Any, Optional, Callable, Union
from enum import Enum
from dataclasses import dataclass
from pathlib import Path


class ColumnType(Enum):
    """Поддерживаемые типы данных колонок"""
    STRING = "string"
    INT = "int"
    FLOAT = "float"
    BOOL = "bool"
    ANY = "any"  # Без валидации типа


@dataclass
class ValidationError:
    """Ошибка валидации строки"""
    row_number: int
    column_name: str
    value: Any
    expected_type: ColumnType
    error_message: str


@dataclass
class ParseResult:
    """Результат парсинга CSV файла"""
    data: List[Dict[str, Any]]
    errors: List[ValidationError]
    total_rows: int
    valid_rows: int
    invalid_rows: int


class AsyncCSVParser:
    """Асинхронный парсер CSV файлов с валидацией по схеме"""

    def __init__(self, schema: Dict[str, ColumnType], 
                 encoding: str = 'utf-8',
                 delimiter: str = ',',
                 skip_empty_rows: bool = True,
                 raise_on_error: bool = False):
        """
        Инициализация парсера

        Args:
            schema: Словарь {имя_колонки: тип_данных}
            encoding: Кодировка файла (по умолчанию utf-8)
            delimiter: Разделитель колонок (по умолчанию запятая)
            skip_empty_rows: Пропускать ли пустые строки
            raise_on_error: Бросать исключение при первой ошибке валидации
        """
        self.schema = schema
        self.encoding = encoding
        self.delimiter = delimiter
        self.skip_empty_rows = skip_empty_rows
        self.raise_on_error = raise_on_error

    async def _validate_value(self, column_name: str, value: Any, 
                              row_number: int) -> Optional[ValidationError]:
        """Валидация значения колонки по типу"""
        expected_type = self.schema.get(column_name)
        
        if expected_type is None:
            return None
        
        if value is None or value == '':
            # Пустое значение - считаем ошибкой, если тип не ANY
            if expected_type != ColumnType.ANY:
                return ValidationError(
                    row_number=row_number,
                    column_name=column_name,
                    value=value,
                    expected_type=expected_type,
                    error_message="Пустое значение для обязательного поля"
                )
            return None
        
        try:
            if expected_type == ColumnType.STRING:
                str(value)
            elif expected_type == ColumnType.INT:
                int(value)
            elif expected_type == ColumnType.FLOAT:
                float(value)
            elif expected_type == ColumnType.BOOL:
                if value.lower() not in ('true', 'false', '1', '0', 'yes', 'no'):
                    raise ValueError(f"Неверное булево значение: {value}")
        except (ValueError, TypeError) as e:
            return ValidationError(
                row_number=row_number,
                column_name=column_name,
                value=value,
                expected_type=expected_type,
                error_message=f"Ошибка конвертации: {str(e)}"
            )
        
        return None

    async def _convert_value(self, column_name: str, value: Any) -> Any:
        """Конвертация значения в нужный тип"""
        expected_type = self.schema.get(column_name)
        
        if expected_type is None or expected_type == ColumnType.ANY:
            return value
        
        if value is None or value == '':
            return ''
        
        try:
            if expected_type == ColumnType.STRING:
                return str(value).strip()
            elif expected_type == ColumnType.INT:
                return int(value)
            elif expected_type == ColumnType.FLOAT:
                return float(value)
            elif expected_type == ColumnType.BOOL:
                return value.lower() in ('true', '1', 'yes')
        except (ValueError, TypeError):
            # Возвращаем оригинальное значение при ошибке конвертации
            return value
        
        return value

    async def _read_file(self, file_path: Union[str, Path]) -> List[str]:
        """Асинхронное чтение файла"""
        import aiofiles
        
        try:
            async with aiofiles.open(file_path, 'r', encoding=self.encoding) as f:
                content = await f.read()
                return content.splitlines()
        except UnicodeDecodeError as e:
            raise ValueError(f"Ошибка кодировки файла. Попробуйте другую кодировку (текущая: {self.encoding}). Ошибка: {str(e)}")
        except FileNotFoundError:
            raise FileNotFoundError(f"Файл не найден: {file_path}")
        except Exception as e:
            raise RuntimeError(f"Ошибка чтения файла: {str(e)}")

    async def parse(self, file_path: Union[str, Path]) -> ParseResult:
        """
        Парсинг CSV файла
        
        Args:
            file_path: Путь к файлу
            
        Returns:
            ParseResult с данными и ошибками валидации
        """
        data = []
        errors = []
        total_rows = 0
        valid_rows = 0
        invalid_rows = 0
        
        try:
            lines = await self._read_file(file_path)
            
            if not lines:
                return ParseResult(
                    data=[],
                    errors=[ValidationError(
                        row_number=0,
                        column_name="",
                        value=None,
                        expected_type=ColumnType.ANY,
                        error_message="Файл пуст"
                    )],
                    total_rows=0,
                    valid_rows=0,
                    invalid_rows=1
                )
            
            # Парсинг заголовков
            reader = csv.reader([lines[0]], delimiter=self.delimiter)
            headers = next(reader)
            
            if not headers:
                raise ValueError("Файл не содержит заголовков")
            
            # Проверка наличия всех колонок из схемы
            missing_columns = set(self.schema.keys()) - set(headers)
            if missing_columns:
                errors.append(ValidationError(
                    row_number=0,
                    column_name=", ".join(missing_columns),
                    value=None,
                    expected_type=ColumnType.ANY,
                    error_message=f"Отсутствуют колонки в файле: {missing_columns}"
                ))
            
            # Обработка строк данных
            for i, line in enumerate(lines[1:], start=2):
                total_rows += 1
                
                if not line.strip():
                    if self.skip_empty_rows:
                        continue
                    else:
                        errors.append(ValidationError(
                            row_number=i,
                            column_name="",
                            value=line,
                            expected_type=ColumnType.ANY,
                            error_message="Пустая строка"
                        ))
                        invalid_rows += 1
                        if self.raise_on_error:
                            raise ValueError(f"Ошибка валидации на строке {i}: Пустая строка")
                        continue
                
                try:
                    row_reader = csv.reader([line], delimiter=self.delimiter)
                    values = next(row_reader)
                    
                    # Проверка количества колонок
                    if len(values) != len(headers):
                        errors.append(ValidationError(
                            row_number=i,
                            column_name="",
                            value=values,
                            expected_type=ColumnType.ANY,
                            error_message=f"Неверное количество колонок: ожидалось {len(headers)}, получено {len(values)}"
                        ))
                        invalid_rows += 1
                        if self.raise_on_error:
                            raise ValueError(f"Ошибка валидации на строке {i}: Неверное количество колонок")
                        continue
                    
                    # Валидация и конвертация значений
                    row_dict = {}
                    row_errors = []
                    
                    for j, (header, value) in enumerate(zip(headers, values)):
                        validation_error = await self._validate_value(header, value, i)
                        
                        if validation_error:
                            errors.append(validation_error)
                            row_errors.append(header)
                        else:
                            converted_value = await self._convert_value(header, value)
                            row_dict[header] = converted_value
                    
                    if not row_errors:
                        data.append(row_dict)
                        valid_rows += 1
                    else:
                        invalid_rows += 1
                        
                except Exception as e:
                    errors.append(ValidationError(
                        row_number=i,
                        column_name="",
                        value=line,
                        expected_type=ColumnType.ANY,
                        error_message=f"Ошибка парсинга строки: {str(e)}"
                    ))
                    invalid_rows += 1
                    
                    if self.raise_on_error:
                        raise ValueError(f"Ошибка валидации на строке {i}: {str(e)}")
        
        except Exception as e:
            errors.append(ValidationError(
                row_number=0,
                column_name="",
                value=None,
                expected_type=ColumnType.ANY,
                error_message=f"Критическая ошибка парсинга: {str(e)}"
            ))
            
            if self.raise_on_error:
                raise
        
        return ParseResult(
            data=data,
            errors=errors,
            total_rows=total_rows,
            valid_rows=valid_rows,
            invalid_rows=invalid_rows
        )

    async def parse_to_list(self, file_path: Union[str, Path]) -> List[Dict[str, Any]]:
        """
        Парсинг файла с возвратом только списка словарей (без ошибок)
        
        Args:
            file_path: Путь к файлу
            
        Returns:
            Список словарей с данными
        """
        result = await self.parse(file_path)
        
        if result.errors and self.raise_on_error:
            raise ValueError(f"Обнаружено {len(result.errors)} ошибок валидации")
        
        return result.data

    def validate_schema(self, file_path: Union[str, Path]) -> bool:
        """
        Проверка наличия всех колонок из схемы в файле (синхронно)
        
        Args:
            file_path: Путь к файлу
            
        Returns:
            True если все колонки присутствуют
        """
        try:
            with open(file_path, 'r', encoding=self.encoding) as f:
                reader = csv.reader(f, delimiter=self.delimiter)
                headers = next(reader)
                
                missing_columns = set(self.schema.keys()) - set(headers)
                return len(missing_columns) == 0
        except Exception:
            return False


# Пример использования
async def main():
    schema = {
        'id': ColumnType.INT,
        'name': ColumnType.STRING,
        'age': ColumnType.FLOAT,
        'active': ColumnType.BOOL,
        'email': ColumnType.STRING
    }
    
    parser = AsyncCSVParser(
        schema=schema,
        encoding='utf-8',
        skip_empty_rows=True,
        raise_on_error=False
    )
    
    result = await parser.parse('data.csv')
    
    print(f"Всего строк: {result.total_rows}")
    print(f"Валидных строк: {result.valid_rows}")
    print(f"Невалидных строк: {result.invalid_rows}")
    
    if result.errors:
        print("\nОшибки валидации:")
        for error in result.errors[:5]:  # Показать первые 5 ошибок
            print(f"  Строка {error.row_number}: {error.column_name} - {error.error_message}")
    
    print("\nДанные (первые 3 записи):")
    for record in result.data[:3]:
        print(record)


if __name__ == '__main__':
    asyncio.run(main())
```

### Основные возможности:

1. **Асинхронное чтение** — использует `aiofiles` для неблокирующего чтения файлов
2. **Валидация типов** — поддерживает `int`, `float`, `str`, `bool`, `any`
3. **Обработка ошибок**:
   - Неправильный тип данных
   - Пустые строки
   - Проблемы с кодировкой
   - Отсутствующие колонки
4. **Гибкая настройка** — можно пропускать пустые строки или бросать исключения при ошибках
5. **Type hints** — полная аннотация типов для всех методов и классов

### Установка зависимостей:

```bash
pip install aiofiles
```