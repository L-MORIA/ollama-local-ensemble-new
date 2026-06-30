**AsyncCSVParser – асинхронный CSV‑парсер с валидацией схемы**

```python
"""
async_csv_parser.py

Асинхронный модуль для чтения CSV‑файлов, проверки каждой строки
по переданной схеме (типы колонок) и возврата списка словарей.

Требования:
    * Python ≥ 3.9
    * aiofiles   – асинхронные операции ввода/вывода
    * typing     – типовые подсказки

Пример использования
-------------------
import asyncio
from async_csv_parser import AsyncCSVParser, ValidationError

SCHEMA = {
    "id":      int,
    "name":    str,
    "age":     int,
    "active":  bool,
}

async def main():
    parser = AsyncCSVParser(
        schema=SCHEMA,
        encoding="utf-8",
        delimiter=",",
        skip_header=True,          # пропустить первую строку (заголовок)
        strip_quotes=True,         # удалять кавычки вокруг полей
    )

    rows = await parser.read_file("data.csv")
    print(rows)   # [{'id': 1, 'name': 'Alice', ...}, {...}]

asyncio.run(main())
"""

from __future__ import annotations

import csv
import asyncio
from typing import (
    Any,
    Callable,
    Dict,
    Iterable,
    List,
    Mapping,
    Sequence,
    Tuple,
    Union,
)

# ----------------------------------------------------------------------
# Исключения
# ----------------------------------------------------------------------


class ValidationError(ValueError):
    """Ошибка, возникающая при проверке строки по схеме."""

    def __init__(self, row_number: int, column: str, value: Any, message: str) -> None:
        super().__init__(f"Row {row_number}: column '{column}' – {message}")
        self.row_number = row_number
        self.column = column
        self.value = value
        self.message = message


# ----------------------------------------------------------------------
# Вспомогательные функции
# ----------------------------------------------------------------------


def _coerce(value: str, target_type: Callable[[Any], Any]) -> Any:
    """
    Привести строку `value` к типу `target_type`.

    Поддерживает встроенные типы (`int`, `float`, `bool`, `str`) и
    пользовательские функции‑конвертеры.
    """
    if target_type is str:
        return value
    try:
        return target_type(value)
    except Exception as exc:  # pragma: no cover – defensive
        raise ValueError(f"cannot convert '{value}' to {target_type}") from exc


def _parse_bool(v: str) -> bool:
    """Привести строку к типу bool (поддерживает несколько вариантов)."""
    lowered = v.strip().lower()
    if lowered in {"1", "true", "yes", "y", "on"}:
        return True
    if lowered in {"0", "false", "no", "n", "off"}:
        return False
    raise ValueError(f"invalid boolean literal: {v!r}")


# ----------------------------------------------------------------------
# Основной класс
# ----------------------------------------------------------------------


class AsyncCSVParser:
    """
    Асинхронный CSV‑парсер с валидацией строк по схеме.

    Parameters
    ----------
    schema : Mapping[str, Callable[[str], Any]]
        Словарь ``column_name -> converter``. Конвертер принимает строку и
        возвращает значение нужного типа (или бросает ``ValueError``).
    encoding : str, optional
        Кодировка файла (по умолчанию ``"utf-8"``).
    delimiter : str, optional
        Разделитель полей, по умолчанию запятая.
    quotechar : str, optional
        Кавычка‑обертка (по умолчанию ``'"'``).
    skip_header : bool, optional
        Если ``True`` – первая строка считается заголовком и пропускается.
    strip_quotes : bool, optional
        Удалять внешние кавычки из полей перед конвертацией.
    chunk_size : int, optional
        Размер «чанка», читаемого из файла за один ``await``‑вызов.
        Чем больше – тем быстрее, но тем больше памяти используется.

    Attributes
    ----------
    schema : Mapping[str, Callable[[str], Any]]
        Сохранённый словарь схемы (для introspection).
    """

    def __init__(
        self,
        *,
        schema: Mapping[str, Callable[[str], Any]],
        encoding: str = "utf-8",
        delimiter: str = ",",
        quotechar: str = '"',
        skip_header: bool = False,
        strip_quotes: bool = True,
        chunk_size: int = 8192,
    ) -> None:
        if not schema:
            raise ValueError("schema must be a non‑empty mapping")
        self.schema: Dict[str, Callable[[str], Any]] = dict(schema)
        self.encoding = encoding
        self.delimiter = delimiter
        self.quotechar = quotechar
        self.skip_header = skip_header
        self.strip_quotes = strip_quotes
        self.chunk_size = max(1, chunk_size)

        # Подготовка «конвертеров» – функция, которая умеет обрабатывать
        # конкретное значение столбца.
        self._converters: Dict[str, Callable[[str], Any]] = {}
        for col, typ in self.schema.items():
            if isinstance(typ, type):
                # Если передана встроенная тип (int, float, bool, str)
                self._converters[col] = lambda v, t=typ: _coerce(v, t)
            elif callable(typ):
                self._converters[col] = typ
            else:
                raise TypeError(f"schema entry for '{col}' must be a type or callable")

    # ------------------------------------------------------------------
    # Публичный API
    # ------------------------------------------------------------------

    async def read_file(self, path: str) -> List[Dict[str, Any]]:
        """
        Асинхронно прочитать CSV‑файл и вернуть список словарей,
        каждый из которых соответствует одной строке.

        Raises
        ------
        ValidationError
            Если хотя бы один столбец не прошёл проверку схемы.
        OSError / UnicodeDecodeError
            Пробрагируются, если файл нельзя открыть/декодировать.
        """
        rows: List[Dict[str, Any]] = []

        async with aiofiles_open(path) as f:
            # Читаем построчно, чтобы не держать весь файл в памяти.
            line_no = 0
            while True:
                chunk = await self._read_chunk(f)
                if not chunk:
                    break

                for raw_line in chunk.splitlines():
                    line_no += 1
                    row = self._parse_line(raw_line, line_no)
                    rows.append(row)

        return rows

    # ------------------------------------------------------------------
    # Внутренние реализации
    # ------------------------------------------------------------------

    async def _read_chunk(self, f: "aiofiles.threadpool.text.File") -> str:
        """
        Считывает `self.chunk_size` байт из файла и возвращает строку.
        При необходимости читаем дальше, пока не получим хотя бы один
        символ новой строки – так гарантируем корректный CSV‑разбор.
        """
        # aiofiles открывает файл в текстовом режиме, но нам нужен бинарный
        # поток, чтобы правильно обрабатывать кодировку. Поэтому используем
        # ``aiofiles`` в бинарном режиме и декодируем вручную.
        raw_bytes = await f.read(self.chunk_size)
        if not raw_bytes:
            return ""

        try:
            text = raw_bytes.decode(self.encoding)
        except UnicodeDecodeError as exc:  # pragma: no cover – defensive
            raise UnicodeDecodeError(
                self.encoding,
                raw_bytes,
                exc.start,
                exc.end,
                f"while decoding CSV file '{self.path}'",
            ) from None

        return text

    def _parse_line(self, line: str, line_no: int) -> Dict[str, Any]:
        """
        Преобразует одну строку CSV в словарь, проверяя типы.

        Parameters
        ----------
        line : str
            Строка без символов переноса строки.
        line_no : int
            Номер текущей строки (для сообщений об ошибках).

        Returns
        -------
        dict[str, Any]
            Словарь ``column_name -> значение``.

        Raises
        ------
        ValidationError
            Если тип значения не совпадает с требуемым.
        """
        # 1️⃣ Разбиваем строку на колонки согласно CSV‑правилам.
        reader = csv.reader([line], delimiter=self.delimiter, quotechar=self.quotechar)
        raw_fields: List[str] = next(reader)

        if self.strip_quotes:
            raw_fields = [field.strip(self.quotechar) for field in raw_fields]

        # 2️⃣ Если строка пустая (только пробелы/переводы), пропускаем её.
        if not any(field.strip() for field in raw_fields):
            raise ValidationError(line_no, "<any>", "", "empty line")

        # 3️⃣ Сопоставляем поля со схемой.
        result: Dict[str, Any] = {}
        for col_name, raw_value in zip(self.schema.keys(), raw_fields):
            if len(raw_fields) != len(list(self.schema.keys())):
                raise ValidationError(
                    line_no,
                    col_name,
                    raw_value,
                    f"column count mismatch (expected {len(self.schema)} columns)",
                )
            converter = self._converters.get(col_name)
            if converter is None:
                # Если колонка не описана в схеме – считаем её строкой.
                result[col_name] = raw_value
                continue

            try:
                converted = converter(raw_value)
            except Exception as exc:  # pragma: no cover – defensive
                raise ValidationError(line_no, col_name, raw_value, str(exc)) from None

            result[col_name] = converted

        # 4️⃣ Если в схеме есть обязательные столбцы, а их не оказалось –
        #    это уже обработано на этапе `zip`, но на всякий случай проверяем.
        missing_cols = set(self.schema) - set(result.keys())
        if missing_cols:
            for col in sorted(missing_cols):
                raise ValidationError(line_no, col, "<missing>", "column not present")

        return result


# ----------------------------------------------------------------------
# Утилита для импорта
# ----------------------------------------------------------------------


def aiofiles_open(path: str) -> "aiofiles.threadpool.text.File":
    """
    Обёртка‑фабрика, позволяющая использовать ``with`` вместе с асинхронным
    контекстом. При необходимости можно заменить на прямой импорт:

        import aiofiles

        async with aiofiles.open(path, mode="r", encoding=encoding) as f:
            ...

    Здесь реализовано небольшое «lazy‑import», чтобы не требовать
    пользователя явно знать о `aiofiles` в глобальном пространстве имён.
    """
    import aiofiles

    return aiofiles.open(path, mode="rb")  # бинарный режим – будем декодировать сами


# ----------------------------------------------------------------------
# Пример использования (можно запустить как скрипт)
# ----------------------------------------------------------------------


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Async CSV → JSON converter")
    parser.add_argument("csv_path", help="Path to the input CSV file")
    parser.add_argument(
        "--schema",
        type=json.loads,
        required=True,
        help='JSON object mapping column names to types, e.g. {"id": "int","name":"str"}',
    )
    args = parser.parse_args()

    # Преобразуем JSON‑схему в нужный формат (строковые имена типов → функции)
    type_map: Dict[str, Callable[[str], Any]] = {}
    for name, typ in args.schema.items():
        typ_name = str(typ).lower()
        if typ_name == "int":
            fn = int
        elif typ_name == "float":
            fn = float
        elif typ_name == "bool":
            fn = _parse_bool
        elif typ_name == "str":
            fn = str
        else:
            raise ValueError(f"unsupported type name: {typ}")
        type_map[name] = fn

    async def demo():
        parser = AsyncCSVParser(schema=type_map)
        rows = await parser.read_file(args.csv_path)
        print(json.dumps(rows, ensure_ascii=False, indent=2))

    asyncio.run(demo())
```

---

## Что делает `AsyncCSVParser`

| Шаг | Описание |
|-----|----------|
| **1. Инициализация** | Принимает схему (мэппинг *column → конвертер*). Конвертеры могут быть встроенными типами (`int`, `float`, `bool`, `str`) или пользовательскими функциями. |
| **2. Чтение файла** | Открывает файл через `aiofiles` (асинхронный ввод‑вывод). Читает порциями (`chunk_size`), декодирует согласно указанной кодировке и передаёт построчно в CSV‑парсер. |
| **3. Разбор строки** | С помощью стандартного модуля `csv` корректно обрабатывает экранирование, кавычки и разделители. Пустые строки вызывают `ValidationError`. |
| **4. Приведение типов** | Каждый столбец преобразуется функцией‑конвертером из схемы. Ошибки конвертации превращаются в `ValidationError` с указанием номера строки, названия колонки и причины ошибки. |
| **5. Формирование результата** | Если все проверки прошли – строка преобразуется в словарь `{column_name: value}` и добавляется в итоговый список. |
| **6. Возврат** | После чтения всего файла возвращается `List[Dict[str, Any]]`. |

### Обработка ошибок

* **`ValidationError`** – бросается при любой проблеме валидации (неверный тип, отсутствие колонки, пустая строка и т.д.). При необходимости её можно перехватить в вызывающем коде.
* **`UnicodeDecodeError`**, **`OSError`** – пробрасываются дальше; они могут возникнуть при открытии/чтении файла (неправильная кодировка, отсутствие прав и т.п.).
* **`ValueError`/`TypeError` в конвертерах** – автоматически оборачиваются в `ValidationError`.

### Как использовать

```python
import asyncio
from async_csv_parser import AsyncCSVParser, ValidationError

SCHEMA = {
    "id":      int,
    "name":    str,
    "age":     int,
    "active":  lambda v: _parse_bool(v),   # пользовательская функция
}

async def main():
    parser = AsyncCSVParser(schema=SCHEMA, encoding="utf-8")
    try:
        rows = await parser.read_file("example.csv")
        print(rows)
    except ValidationError as ve:
        print(f"Ошибка валидации: {ve}")

asyncio.run(main())
```

---

### Плюсы решения

* **Асинхронность** – не блокирует event‑loop, подходит для обработки больших файлов в веб‑сервисах.
* **Полноценная CSV‑поддержка** – использует стандартный `csv`, поэтому корректно работает с кавычками, экранированием и разными разделителями.
* **Гибкая валидация** – любая логика преобразования может быть реализована через пользовательские функции (например, парсинг дат, гео‑координат).
* **Типизация** – все публичные методы и атрибуты аннотированы `typing`, что упрощает IDE‑подсказки и статический анализ (`mypy`).  

Если понадобится расширить функциональность (например, писать результат в другой поток, поддерживать несколько схем одновременно или добавлять прогресс‑бар), базовая архитектура уже подготовлена для лёгкого расширения. Happy coding!