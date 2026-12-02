"""
Merge sort — hand-written, stable, O(n log n).

Used by: ranking search results and ordering alternative routes by cost.

Idea (divide and conquer):
  1. SPLIT the list into two halves.
  2. Recursively SORT each half.
  3. MERGE the two sorted halves by repeatedly taking the smaller front item.

    [5, 2, 4, 1]
    split  ->  [5, 2]        [4, 1]
    sort   ->  [2, 5]        [1, 4]
    merge  ->  1 (right), 2 (left), 4 (right), 5 (left)  ->  [1, 2, 4, 5]

Stable: when two items have EQUAL keys, the one from the LEFT half is taken
first, so equal items keep their original relative order. That matters when we
rank by several criteria.

Time  O(n log n) in every case (best, average, worst): log n levels of
      splitting, and O(n) merge work per level.
Space O(n) extra for the merged lists. Recursion depth is only O(log n).
"""


def merge_sort(items, key=None, reverse=False):
    """Return a NEW sorted list. The input is never modified.

    key     -- function mapping an item to the value to compare (default: the item)
    reverse -- True for descending order (still stable)
    """
    if key is None:
        key = _identity
    copy = [x for x in items]
    return _sort(copy, key, reverse)


def _identity(x):
    return x


def _sort(items, key, reverse):
    n = len(items)
    if n <= 1:                       # base case: 0 or 1 items are already sorted
        return items
    mid = n // 2
    left = _sort(items[:mid], key, reverse)
    right = _sort(items[mid:], key, reverse)
    return _merge(left, right, key, reverse)


def _merge(left, right, key, reverse):
    merged = []
    i = j = 0
    while i < len(left) and j < len(right):
        kl, kr = key(left[i]), key(right[j])
        # Take from LEFT unless RIGHT must STRICTLY come first. That is the
        # stability rule: ties always go to the left (earlier) item.
        if reverse:
            take_left = not (kl < kr)    # descending: left when kl >= kr
        else:
            take_left = not (kr < kl)    # ascending:  left when kl <= kr
        if take_left:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1
    # One half is used up; copy over whatever remains in the other one.
    while i < len(left):
        merged.append(left[i])
        i += 1
    while j < len(right):
        merged.append(right[j])
        j += 1
    return merged
