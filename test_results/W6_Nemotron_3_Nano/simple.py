```python
def merge_sort(arr):
    """
    Merge‑sort implementation.

    This function recursively splits the input list, sorts each half,
    and then merges the two sorted halves into a new sorted list.

    Args:
        arr (list): A list of comparable items (e.g., numbers).

    Returns:
        list: A **new** list containing all elements from ``arr`` in
              non‑decreasing order.

    Time Complexity:
        O(n log n) – each level of recursion processes every element once,
        and there are ⌈log₂ n⌉ levels.

    Space Complexity:
        O(n) – auxiliary lists are created during the merge steps.
    """
    # Base case: a list of length 0 or 1 is already sorted
    if len(arr) <= 1:
        return arr[:]                     # return a shallow copy

    # Split the list into two halves
    mid = len(arr) // 2
    left_half  = merge_sort(arr[:mid])
    right_half = merge_sort(arr[mid:])

    # Merge the sorted halves
    merged = []
    i = j = 0
    while i < len(left_half) and j < len(right_half):
        if left_half[i] <= right_half[j]:
            merged.append(left_half[i])
            i += 1
        else:
            merged.append(right_half[j])
            j += 1

    # Append any remaining items (only one of the two loops will add elements)
    merged.extend(left_half[i:])
    merged.extend(right_half[j:])

    return merged
```

**Usage example**

```python
>>> unsorted = [42, 5, 17, 8, 3]
>>> merge_sort(unsorted)
[3, 5, 8, 17, 42]
```

The function does **not** modify the original list; it returns a new sorted list. The docstring explicitly mentions the `O(n log n)` time complexity of merge sort.