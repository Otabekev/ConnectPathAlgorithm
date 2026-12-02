"""
Stack (LIFO: last in, first out) — hand-written, backed by a dynamic array.

Used by: DFS (an explicit stack instead of recursion) and the BST's iterative
traversals (so a badly unbalanced tree can never hit Python's recursion limit).

We only touch the END of the array (append to the last slot, remove the last
slot). Those are the array's primitive operations and cost amortized O(1).
No library stack or deque is used.

Operations          Time
push(x)             O(1) amortized
pop()               O(1) amortized
peek(), len()       O(1)
"""


class Stack:
    def __init__(self):
        self._items = []

    def push(self, value):
        self._items.append(value)

    def pop(self):
        if not self._items:
            raise IndexError("pop from empty stack")
        return self._items.pop()

    def peek(self):
        if not self._items:
            raise IndexError("peek from empty stack")
        return self._items[-1]

    def is_empty(self):
        return len(self._items) == 0

    def __len__(self):
        return len(self._items)
