Вот ваш код:

```python
def merge_sort(arr):
    """
    Функция, реализующая алгоритм сортировки слиянием.
    
    Временная сложность: O(n log n) - каждая операция делит список на половину, 
    и мы делаем это log n раз (поскольку мы всегда делим массив на 2). Таким образом, 
    временная сложность операции merge_sort в худшем случае составляет O(n log n).
    
    Параметры:
    arr (list): список чисел для сортировки.
    
    Возвращает:
    list: отсортированный список.
    """
    if len(arr) <= 1:  # базовый случай
        return arr

    mid = len(arr) // 2  # находим середину списка
    left_half = merge_sort(arr[:mid])  # рекурсивно делим левую половину
    right_half = merge_sort(arr[mid:])  # и правую
    
    return merge(left_half, right_half)  # слияние отсортированных половин

def merge(left, right):
    """
    Функция для слияния двух списков.
    
    Параметры:
    left (list): левая часть списка.
    right (list): правая часть списка.
    
    Возвращает:
    list: отсортированный слиянием списков.
    """
    merged = []  # результат слияния
    left_index = 0  # индекс левого списка
    right_index = 0  # индекс правого списка
    
    # пока в обоих списках есть необработанные элементы
    while left_index < len(left) and right_index < len(right):
        if left[left_index] <= right[right_index]:  # наименьший из двух становится следующим в слиянии
            merged.append(left[left_index])
            left_index += 1
        else:
            merged.append(right[right_index])
            right_index += 1
            
    # если остались необработанные элементы в левом списке, добавляем их в конец слияния
    merged.extend(left[left_index:])
    
    # аналогично для правого списка
    merged.extend(right[right_index:])
    
    return merged  # возвращаем отсортированное слиянием списков
```
