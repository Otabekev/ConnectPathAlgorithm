"""
Binary min-heap (a priority queue) — hand-written, array-based.

Used by: Dijkstra (which person to settle next) and Yen's K-shortest-paths
(which candidate route is cheapest).

Layout: a complete binary tree stored in a plain list. For the entry at index i:
    parent = (i - 1) // 2      left child = 2i + 1      right child = 2i + 2
Heap property: every parent's priority <= its children's priorities, so the
minimum is always at index 0.

            [0] 2
           /     \\
       [1] 5     [2] 3          stored as  [2, 5, 3, 9, 7]
       /   \\
   [3] 9  [4] 7

Ties: each entry also stores an insertion counter, so equal priorities come out
in the order they were pushed (FIFO). That makes results deterministic, and we
never have to compare the stored items themselves.

Operations          Time
push(p, item)       O(log n)   append at the end, then sift UP
pop()               O(log n)   move the last entry to the root, then sift DOWN
peek(), len()       O(1)
"""


class MinHeap:
    def __init__(self):
        self._data = []      # each entry: [priority, seq, item]
        self._seq = 0        # insertion counter used to break ties

    # ---- public API --------------------------------------------------------
    def push(self, priority, item):
        self._data.append([priority, self._seq, item])
        self._seq += 1
        self._sift_up(len(self._data) - 1)

    def pop(self):
        """Remove and return (priority, item) with the smallest priority."""
        if not self._data:
            raise IndexError("pop from empty heap")
        root = self._data[0]
        last = self._data.pop()          # take the last slot off the array
        if self._data:                   # anything left? put `last` at the root
            self._data[0] = last
            self._sift_down(0)           # and let it sink to its place
        return root[0], root[2]

    def peek(self):
        if not self._data:
            raise IndexError("peek from empty heap")
        return self._data[0][0], self._data[0][2]

    def is_empty(self):
        return len(self._data) == 0

    def __len__(self):
        return len(self._data)

    # ---- internals ---------------------------------------------------------
    def _less(self, i, j):
        """True if the entry at i must come out before the entry at j."""
        a, b = self._data[i], self._data[j]
        if a[0] != b[0]:
            return a[0] < b[0]
        return a[1] < b[1]               # equal priority: earlier push first

    def _swap(self, i, j):
        self._data[i], self._data[j] = self._data[j], self._data[i]

    def _sift_up(self, i):
        """Move entry i up while it is smaller than its parent."""
        while i > 0:
            parent = (i - 1) // 2
            if self._less(i, parent):
                self._swap(i, parent)
                i = parent
            else:
                break

    def _sift_down(self, i):
        """Move entry i down while a child is smaller; swap with the SMALLER child."""
        n = len(self._data)
        while True:
            left = 2 * i + 1
            right = left + 1
            smallest = i
            if left < n and self._less(left, smallest):
                smallest = left
            if right < n and self._less(right, smallest):
                smallest = right
            if smallest == i:            # heap property holds here: done
                break
            self._swap(i, smallest)
            i = smallest
