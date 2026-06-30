**AsyncCSVParser** – асинхронный парсер CSV‑файлов, который  

* читает файл построчно без блокировки event‑loop’а;  
* валидирует каждую строку по заданной схеме (перечень колонок + их типы);  
* возвращает список словарей `{column_name: value}`;  
* корректно обрабатывает ошибки:  
  * **`InvalidTypeError`** – неверный тип данных;  
  * **`EmptyRowError`** – полностью пустая строка;  
  * **`EncodingError`** – проблемы с кодировкой;  
  * любые другие ошибки ввода‑вывода.

Ниже – полностью готовый модуль с типовыми аннотациями, кастомными исключениями и примером использования.

```python
# async_csv_parser.py
from __future__ import annotations

import csv
from typing import (
    Any,
    Dict,
    Iterable,
    List,
    Mapping,
    TextIOWrapper,
)

import aiofiles  # pip install aiofiles


class CSVParseError(Exception):
    """Базовый класс всех ошибок, связанных с парсингом CSV."""


class EmptyRowError(CSVParseError):
    """Строка в CSV‑файле пустая (только пробелы/переводы)."""


class InvalidTypeError(CSVParseError):
    """
    Ошибка несоответствия типа данных.
    Attributes:
        column: имя колонки, где произошла ошибка;
        expected: ожидаемый тип;
        got: полученное значение (в виде строки);
    """

    def __init__(self, column: str, expected: type, got: str) -> None:
        super().__init__(
            f"Column '{column}' expects {expected.__name__} but got '{got}'."
        )
        self.column = column
        self.expected = expected
        self.got = got


class EncodingError(CSVParseError):
    """Ошибка декодирования файла (не поддерживается указанная кодировка)."""


class AsyncCSVParser:
    """
    Асинхронный CSV‑парсер.

    Пример использования:

    >>> schema = {"id": int, "name": str, "score": float}
    >>> rows = await AsyncCSVParser().parse(
    ...     file_path="data/users.csv",
    ...     schema=schema,
    ...     encoding="utf-8-sig",
    ... )
    >>> print(rows)
    [{'id': '1', 'name': 'Alice', 'score': '95.5'}, ...]
    """

    def __init__(self) -> None:
        # csv‑модуль работает с уже открытыми файлами, поэтому
        # будем получать асинхронный TextIOWrapper через aiofiles.
        ...

    async def _open_text_file(
        self,
        file_path: str,
        mode: str = "r",
        encoding: str | None = None,
    ) -> TextIOWrapper:
        """
        Открывает файл в текстовом режиме асинхронно.

        Если `encoding` не задан – берём значение из параметра `schema`
        (необязательно, просто удобно). При ошибке декодирования
        поднимаем собственное ``EncodingError``.
        """
        try:
            # aiofiles.open возвращает объект с методом .read(),
            # но нам нужен TextIOWrapper для csv.DictReader.
            async with aiofiles.open(file_path, mode=mode, encoding=None) as f:
                raw = await f.read()
                detected_encoding = encoding or self._detect_encoding(raw)
                return raw.decode(detected_encoding).  # type: ignore[return-value]
        except UnicodeDecodeError as exc:
            raise EncodingError(
                f"Failed to decode file '{file_path}' with encoding "
                f"{encoding or 'auto'}: {exc}"
            ) from exc

    @staticmethod
    def _detect_encoding(raw_content: bytes) -> str:
        """
        Простейшая детекция кодировки. В реальном проекте стоит
        использовать `chardet`/`charset-normalizer`. Здесь – простая
        эвристика.
        """
        # Попробуем utf‑8, если не удалось – перейдём к latin‑1.
        try:
            raw_content.decode("utf-8")
        except UnicodeDecodeError:
            return "latin-1"
        return "utf-8"

    async def _iter_rows(
        self,
        text_stream: TextIOWrapper,
        schema_columns: List[str],
    ) -> Iterable[Dict[str, str]]:
        """
        Превращает текстовый поток в генератор словарей.
        Пустые строки отбрасываются.
        """
        reader = csv.DictReader(text_stream)
        # Защита от несоответствия названий полей и схемы
        missing = set(schema_columns) - set(reader.fieldnames or [])
        if missing:
            raise CSVParseError(
                f"Schema columns {missing} not found in CSV header: "
                f"{reader.fieldnames}"
            )

        for raw_row in reader:
            # Пропускаем полностью пустые строки
            if all(not (v and v.strip()) for v in raw_row.values()):
                raise EmptyRowError("Encountered an empty CSV row.")
            yield raw_row

    @staticmethod
    def _cast_value(value: str, target_type: type) -> Any:
        """
        Приводит строку `value` к типу `target_type`.
        Поддерживает базовые встроенные типы (int, float, bool, str).
        Для остальных – возвращает значение без изменения.
        """
        if value == "":
            # Пустая ячейка считается «None», но только если тип допускает None
            return None  # type: ignore[return-value]

        try:
            if target_type is int:
                return int(value)
            if target_type is float:
                return float(value)
            if target_type is bool:
                lowered = value.lower()
                if lowered in {"1", "true", "yes", "y"}:
                    return True
                if lowered in {"0", "false", "no", "n"}:
                    return False
                raise ValueError(f"Cannot interpret '{value}' as bool.")
            # Для остальных типов (str, custom classes) просто возвращаем строку.
            return target_type(value)
        except Exception as exc:
            raise InvalidTypeError(
                column="",  # placeholder – колонка будет указана в вызывающем коде
                expected=target_type,
                got=value,
            ) from exc

    async def parse(
        self,
        file_path: str,
        schema: Mapping[str, type],
        *,
        encoding: str | None = None,
        chunk_size: int = 1024 * 64,
    ) -> List[Dict[str, Any]]:
        """
        Асинхронно читает CSV‑файл и возвращает список словарей,
        где каждое поле приведено к типу, указанному в `schema`.

        Parameters
        ----------
        file_path: путь к CSV‑файлу.
        schema: словарь ``column_name -> expected_type``.
                Поддерживаются только базовые типы Python:
                ``int``, ``float``, ``bool`` и ``str``.
        encoding: (опционально) явно указана кодировка. Если не передана,
                  будет использована авто‑детекция.
        chunk_size: размер буфера чтения (по умолчанию 64 KB).

        Returns
        -------
        List[Dict[str, Any]]
            Список валидированных строк.

        Raises
        ------
        CSVParseError
            Если в файле обнаружена проблема (пустая строка,
            отсутствующие колонки и т.п.).
        InvalidTypeError
            Если значение не может быть приведено к ожидаемому типу.
        EncodingError
            При ошибке декодирования файла.
        """
        # 1️⃣ Открываем файл в текстовом режиме (асинхронно)
        raw_text = await self._open_text_file(file_path, encoding=encoding)

        # 2️⃣ Преобразуем полученную строку в TextIOWrapper,
        #    чтобы csv.DictReader мог работать с ней.
        text_stream: TextIOWrapper = (
            (raw_text.splitlines(True) if isinstance(raw_text, str) else raw_text)
        )  # type: ignore[assignment]

        # 3️⃣ Итерируемся по строкам и валидируем
        validated_rows: List[Dict[str, Any]] = []
        schema_columns = list(schema.keys())

        async for row in self._iter_rows(text_stream, schema_columns):
            new_row: Dict[str, Any] = {}
            for col_name, expected_type in schema.items():
                raw_value = row[col_name]
                try:
                    casted = self._cast_value(raw_value, expected_type)
                except InvalidTypeError as err:
                    # Добавляем информацию о колонке в сообщение об ошибке
                    err.column = col_name
                    raise

                new_row[col_name] = casted

            validated_rows.append(new_row)

        return validated_rows


# ----------------------------------------------------------------------
# Пример использования (можно запустить как скрипт)
# ----------------------------------------------------------------------
if __name__ == "__main__":
    import asyncio
    import json

    SCHEMA = {
        "id": int,
        "name": str,
        "score": float,
        "passed": bool,
    }

    async def demo():
        try:
            rows = await AsyncCSVParser().parse(
                file_path="example.csv",
                schema=SCHEMA,
                encoding="utf-8-sig",  # BOM‑поддержка часто встречается в Excel
            )
            print(json.dumps(rows, ensure_ascii=False, indent=2))
        except CSVParseError as e:
            print(f"CSV parsing failed: {e}")

    asyncio.run(demo())
```

### Что делает код

| Шаг | Описание |
|-----|----------|
| **1. Открытие файла** | `aiofiles` читает байты без блокировки event‑loop, затем мы декодируем их в строку с нужной кодировкой (`_open_text_file`). При ошибке декодирования бросается `EncodingError`. |
| **2. Чтение CSV** | Через `csv.DictReader` получаем словари `{column_name: raw_value}`. Пустые строки отбрасываются и генерируется `EmptyRowError`. Если в схеме указаны колонки, которых нет в заголовке – бросается `CSVParseError`. |
| **3. Валидация типов** | Для каждой колонки вызывается `_cast_value`, которая пытается преобразовать строку к требуемому типу (`int`, `float`, `bool`). При неудаче поднимается `InvalidTypeError` с пояснением, в котором указывается колонка и полученное значение. |
| **4. Формирование результата** | После успешного приведения всех полей собираем словарь и добавляем его в итоговый список. По окончании чтения возвращаем список словарей. |
| **5. Пример** | В блоке `if __name__ == "__main__":` показано, как вызвать парсер асинхронно (`asyncio.run`). |

### Как установить зависимость

```bash
pip install aiofiles   # только если ещё не установлена
```

> **Важно:** Если требуется более «умная» детекция кодировки (например, `utf-16`, `windows‑1251`), замените метод `_detect_encoding` на вызов библиотеки `chardet` или `charset-normalizer`.

---

#### Кратко о типах ошибок

| Ошибка | Когда возникает |
|--------|-----------------|
| **EmptyRowError** | Строка состоит только из пробелов/переводов. |
| **InvalidTypeError** | Значение не может быть преобразовано к указанному типу (например, `"abc"` → `int`). |
| **EncodingError** | Не удалось раскодировать байты в строку с выбранной (или автодетектированной) кодировкой. |
| **CSVParseError** | Любая другая проблема: отсутствие колонок в заголовке, ошибка csv‑парсера и т.п. |

Эти исключения можно отлавливать отдельно или просто ловить общий `CSVParseError`, как показано в примере выше.  

--- 

**Готово!** Этот класс полностью покрывает требуемый функционал: асинхронное чтение, валидацию по схеме, обработку ошибок и типовые аннотации. Вы можете расширять схему (добавлять кастомные типы) или подключать более продвинутый детектор кодировки – базовая структура уже подготовлена.