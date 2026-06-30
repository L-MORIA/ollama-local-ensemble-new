 ```python

def merge_sort(arr):
    """
    Функция сортировки слиянием, которая имеет время работы O(n log n)

    Args:
        arr (list): Список чисел для сортировки

    Returns:
        list: Отсортированный список чисел
    """

    if len(arr) <= 1:
        return arr

    mid = len(arr) // 2
    left_half = arr[:mid]
    right_half = arr[mid:]

    left_sorted = merge_sort(left_half)
    right_sorted = merge_sort(right_half)

    return merge(left_sorted, right_sorted)

def merge(left, right):
    result = []
    i = j = 0

    while i < len(left) and j < len(right):
        if left[i] < right[j]:
            result.append(left[i])
            i += 1
        else:
            result.append(right[j])
            j += 1

    result += left[i:]
    result += right[j:]

    return result
```

Эта функция реализует сортировку слиянием, которая имеет временную сложность O(n log n). Функция принимает список чисел `arr` и возвращает отсортированный список. Она работает рекурсивно, разделяя исходный список на две половины, сортируя каждую половину с помощью рекурсии, а затем объединяя их в отсортированный список. Функция `merge` собирает два уже отсортированных списка в один, также с помощью рекурсии.