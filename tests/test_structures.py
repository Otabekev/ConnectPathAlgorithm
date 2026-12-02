"""Tests for the hand-written data structures: queue, stack, heap, merge sort, BST."""
import random
import unittest

from engine.bst import BST
from engine.linked_queue import LinkedQueue
from engine.merge_sort import merge_sort
from engine.min_heap import MinHeap
from engine.stack import Stack


class TestLinkedQueue(unittest.TestCase):
    def test_fifo_order(self):
        q = LinkedQueue()
        for x in [1, 2, 3]:
            q.enqueue(x)
        self.assertEqual(len(q), 3)
        self.assertEqual(q.peek(), 1)
        self.assertEqual([q.dequeue(), q.dequeue(), q.dequeue()], [1, 2, 3])
        self.assertTrue(q.is_empty())

    def test_reuse_after_empty(self):
        q = LinkedQueue()
        q.enqueue("a")
        q.dequeue()
        q.enqueue("b")              # tail must have been reset correctly
        q.enqueue("c")
        self.assertEqual([q.dequeue(), q.dequeue()], ["b", "c"])

    def test_empty_raises(self):
        with self.assertRaises(IndexError):
            LinkedQueue().dequeue()
        with self.assertRaises(IndexError):
            LinkedQueue().peek()


class TestStack(unittest.TestCase):
    def test_lifo_order(self):
        s = Stack()
        for x in [1, 2, 3]:
            s.push(x)
        self.assertEqual(s.peek(), 3)
        self.assertEqual([s.pop(), s.pop(), s.pop()], [3, 2, 1])
        self.assertTrue(s.is_empty())

    def test_empty_raises(self):
        with self.assertRaises(IndexError):
            Stack().pop()
        with self.assertRaises(IndexError):
            Stack().peek()


class TestMinHeap(unittest.TestCase):
    def test_pops_in_ascending_order(self):
        rng = random.Random(42)
        for _ in range(50):
            values = [rng.randint(-100, 100) for _ in range(rng.randint(0, 60))]
            h = MinHeap()
            for v in values:
                h.push(v, f"item{v}")
            out = []
            while not h.is_empty():
                out.append(h.pop()[0])
            self.assertEqual(out, sorted(values))

    def test_ties_come_out_fifo(self):
        h = MinHeap()
        h.push(1, "first")
        h.push(0, "zero")
        h.push(1, "second")
        h.push(1, "third")
        self.assertEqual([h.pop()[1] for _ in range(4)],
                         ["zero", "first", "second", "third"])

    def test_tuple_priorities(self):
        h = MinHeap()
        h.push((7, 3), "a")
        h.push((7, 2), "b")
        h.push((5, 9), "c")
        self.assertEqual([h.pop()[1] for _ in range(3)], ["c", "b", "a"])

    def test_empty_raises(self):
        with self.assertRaises(IndexError):
            MinHeap().pop()


class TestMergeSort(unittest.TestCase):
    def test_matches_builtin_sort(self):
        rng = random.Random(7)
        for _ in range(100):
            data = [rng.randint(-50, 50) for _ in range(rng.randint(0, 80))]
            self.assertEqual(merge_sort(data), sorted(data))
            self.assertEqual(merge_sort(data, reverse=True), sorted(data, reverse=True))

    def test_does_not_mutate_input(self):
        data = [3, 1, 2]
        merge_sort(data)
        self.assertEqual(data, [3, 1, 2])

    def test_stable_ascending_and_descending(self):
        rng = random.Random(3)
        data = [(rng.randint(0, 5), i) for i in range(200)]   # many equal keys
        key = lambda pair: pair[0]
        self.assertEqual(merge_sort(data, key=key), sorted(data, key=key))
        self.assertEqual(merge_sort(data, key=key, reverse=True),
                         sorted(data, key=key, reverse=True))

    def test_edge_cases(self):
        self.assertEqual(merge_sort([]), [])
        self.assertEqual(merge_sort([9]), [9])


class TestBST(unittest.TestCase):
    NAMES = ["Omar Farouk", "Ali Hassan", "Tim Park", "Bob Chen", "Sara Kim",
             "Aisha Noor", "Tom Becker", "Tim Allen"]

    def build(self):
        t = BST()
        for i, name in enumerate(self.NAMES):
            t.insert(name, i)
        return t

    def test_exact_search_case_insensitive(self):
        t = self.build()
        self.assertEqual(t.search("tim park"), [2])
        self.assertEqual(t.search("  TIM PARK "), [2])
        self.assertEqual(t.search("nobody"), [])

    def test_in_order_is_alphabetical(self):
        keys = [k for k, _ in self.build().in_order()]
        self.assertEqual(keys, sorted(n.lower() for n in self.NAMES))

    def test_prefix_search_matches_brute_force(self):
        t = self.build()
        for prefix in ["", "t", "ti", "tim", "tim p", "a", "al", "z", "o", "bob chen", "s"]:
            expected = [i for name, i in sorted((n.lower(), i) for i, n in enumerate(self.NAMES))
                        if name.startswith(prefix)]
            self.assertEqual(t.prefix_search(prefix), expected, f"prefix={prefix!r}")

    def test_duplicate_names_keep_all_values(self):
        t = BST()
        t.insert("Sam Wright", 1)
        t.insert("sam wright", 2)
        self.assertEqual(t.search("Sam Wright"), [1, 2])
        self.assertEqual(len(t), 2)

    def test_degenerate_tree_has_no_recursion_limit(self):
        # Inserting in sorted order makes a linked-list-shaped tree, deeper
        # than Python's default recursion limit (1000).
        t = BST()
        n = 3000
        for i in range(n):
            t.insert(f"person {i:05d}", i)
        self.assertEqual(t.height(), n)
        self.assertEqual(len(t.in_order()), n)
        self.assertEqual(t.prefix_search("person 0299"), list(range(2990, 3000)))
        self.assertEqual(t.search("person 02999"), [2999])


if __name__ == "__main__":
    unittest.main()
