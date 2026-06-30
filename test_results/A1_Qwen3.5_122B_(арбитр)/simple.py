```python
def merge_sort(arr):
    """
    Сортирует список чисел с помощью алгоритма сортировки слиянием (merge sort).

    Параметры:
        arr (list): Список чисел для сортировки.

    Возвращает:
        list: Отсортированный по возрастанию список.

    Примеры:
        >>> merge_sort([38, 27, 43, 3, 9, 82, 10])
        [3, 9, 10, 27, 38, 43, 82]
        >>> merge_sort([])
        []
        >>> merge_sort([5])
        [5]

    Сложность:
        Временная сложность: O(n log n) в лучшем, среднем и худшем случаях.
        Пространственная сложность: O(n), так как используется дополнительный массив для слияния.
    """
    if len(arr) <= 1:
        return arr

    mid = len(arr) // 2
    left_half = merge_sort(arr[:mid])
    right_half = merge_sort(arr[mid:])

    return _merge(left_half, right_half)


def _merge(left, right):
    """
    Слияние двух отсортированных списков в один отсортированный список.

    Параметры:
        left (list): Отсортированный левый подмассив.
        right (list): Отсортированный правый подмассив.

    Возвращает:
        list: Объединённый и отсортированный список.
    """
    merged = []
    i = j = 0

    while i < len(left) and j < len(right):
        if left[i] <= right[j]:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1

    # Добавляем оставшиеся элементы
    merged.extend(left[i:])
    merged.extend(right[j:])

    return merged
```