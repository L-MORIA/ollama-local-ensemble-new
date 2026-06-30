```python
import aiofiles
import typing
from typing import Dict, List, Type, Any

class AsyncCSVParser:
    def __init__(self, file_path: str, encoding: str = 'utf-8', schema: Dict[str, Type] = None):
        self.file_path = file_path
        self.encoding = encoding
        self.schema = schema

    async def parse(self) -> List[Dict[str, Any]]:
        if self.schema is None:
            raise ValueError("Schema is required for validation.")
        
        rows = []
        try:
            async with aiofiles.open(self.file_path, mode='r', encoding=self.encoding) as f:
                headers_line = await f.readline()
                if not headers_line:
                    return rows
                
                headers = headers_line.strip().split(',')
                if len(headers) != len(self.schema):
                    raise ValueError(f"Number of headers ({len(headers)}) does not match schema keys ({len(self.schema)})")
                if headers != list(self.schema.keys()):
                    raise ValueError(f"Headers {headers} do not match schema keys {list(self.schema.keys())}")
                
                async for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    
                    fields = line.split(',')
                    if len(fields) != len(headers):
                        continue
                    
                    row = {}
                    for header, field in zip(headers, fields):
                        if header not in self.schema:
                            continue
                        try:
                            row[header] = self.schema[header](field)
                        except (ValueError, TypeError) as e:
                            # Skip this row due to invalid type
                            continue
                    if row:
                        rows.append(row)
        except UnicodeDecodeError as e:
            raise ValueError(f"Encoding error: {e}") from e
        return rows
```