"""
Queue (FIFO: first in, first out) — hand-written singly linked list.

Used by: BFS.

Why a linked list and not a Python list: list.pop(0) has to shift every
remaining element left, which is O(n). Keeping a pointer to the HEAD (where we
remove) and the TAIL (where we add) makes both operations O(1).

    head -> [A] -> [B] -> [C] <- tail
    dequeue() returns A          enqueue(D) links D after C

Operations          Time
enqueue(x)          O(1)   add at the tail
dequeue()           O(1)   remove from the head
peek(), len()       O(1)
"""


class _Node:
    __slots__ = ("value", "next")

    def __init__(self, value):
        self.value = value
        self.next = None


class LinkedQueue:
    def __init__(self):
        self._head = None   # oldest item: dequeue from here
        self._tail = None   # newest item: enqueue here
        self._size = 0

    def enqueue(self, value):
        node = _Node(value)
        if self._tail is None:          # queue was empty
            self._head = node
        else:
            self._tail.next = node      # link after the current last node
        self._tail = node
        self._size += 1

    def dequeue(self):
        if self._head is None:
            raise IndexError("dequeue from empty queue")
        node = self._head
        self._head = node.next
        if self._head is None:          # queue just became empty
            self._tail = None
        self._size -= 1
        return node.value

    def peek(self):
        if self._head is None:
            raise IndexError("peek from empty queue")
        return self._head.value

    def is_empty(self):
        return self._size == 0

    def __len__(self):
        return self._size
