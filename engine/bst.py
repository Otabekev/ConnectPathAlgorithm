"""
Binary Search Tree — hand-written; the people-by-name index.

Each node holds a KEY (the lower-cased name) and a list of VALUES (the person
ids with that name; a list because two people can share a name).

BST rule: every key in a node's LEFT subtree is smaller, every key in its RIGHT
subtree is larger. So an in-order walk (left, node, right) visits keys in
alphabetical order, which means search results come out already sorted with no
separate sort step.

                 "omar farouk"
                /             \\
       "ali hassan"          "tim park"
          \\                  /
         "bob chen"      "sara kim"

Every operation is ITERATIVE (loops plus our own Stack), never recursive, so
even a badly unbalanced tree cannot hit Python's recursion limit. (Inserting
names that are already in alphabetical order turns the tree into a linked list.)

Operations       Average (random-ish order)    Worst (degenerate tree)
insert           O(log n)                      O(n)
search (exact)   O(log n)                      O(n)
prefix_search    O(log n + m), m = matches     O(n)
in_order         O(n)                          O(n)
A self-balancing tree (AVL, red-black) would guarantee O(log n); that is a
possible extension.
"""
from engine.stack import Stack


class _Node:
    __slots__ = ("key", "values", "left", "right")

    def __init__(self, key, value):
        self.key = key
        self.values = [value]
        self.left = None
        self.right = None


class BST:
    def __init__(self):
        self._root = None
        self._size = 0              # number of stored values

    @staticmethod
    def normalize(text):
        return text.strip().lower()

    def insert(self, key, value):
        key = self.normalize(key)
        new = _Node(key, value)
        if self._root is None:
            self._root = new
            self._size += 1
            return
        node = self._root
        while True:
            if key < node.key:
                if node.left is None:
                    node.left = new
                    break
                node = node.left
            elif key > node.key:
                if node.right is None:
                    node.right = new
                    break
                node = node.right
            else:                       # same name: keep both people
                node.values.append(value)
                break
        self._size += 1

    def search(self, key):
        """Exact, case-insensitive match. Returns a list of values (maybe empty)."""
        key = self.normalize(key)
        node = self._root
        while node is not None:
            if key < node.key:
                node = node.left
            elif key > node.key:
                node = node.right
            else:
                return [v for v in node.values]
        return []

    def prefix_search(self, prefix):
        """Every value whose key starts with `prefix`, in alphabetical order.

        A PRUNED in-order traversal. With p = prefix and k = a node's key:
          * Go LEFT only if k > p. If k <= p, everything to the left is
            smaller still, and nothing smaller than p can start with p.
          * Go RIGHT only if k < p or k starts with p. If k >= p but does NOT
            start with p, then k is already past every string beginning with p,
            and the right subtree is larger still.
        So whole subtrees that cannot contain a match are never visited.
        """
        prefix = self.normalize(prefix)
        results = []
        stack = Stack()
        node = self._root
        while node is not None or not stack.is_empty():
            while node is not None:                  # walk left while useful
                stack.push(node)
                node = node.left if node.key > prefix else None
            node = stack.pop()                       # visit
            if node.key.startswith(prefix):
                for v in node.values:
                    results.append(v)
            if node.key < prefix or node.key.startswith(prefix):
                node = node.right                    # right side may match
            else:
                node = None                          # prune right side
        return results

    def in_order(self):
        """All (key, values) pairs in alphabetical order (iterative in-order)."""
        out = []
        stack = Stack()
        node = self._root
        while node is not None or not stack.is_empty():
            while node is not None:
                stack.push(node)
                node = node.left
            node = stack.pop()
            out.append((node.key, [v for v in node.values]))
            node = node.right
        return out

    def height(self):
        """Number of levels on the longest root-to-leaf path (0 when empty)."""
        if self._root is None:
            return 0
        best = 0
        stack = Stack()
        stack.push((self._root, 1))
        while not stack.is_empty():
            node, depth = stack.pop()
            if depth > best:
                best = depth
            if node.left is not None:
                stack.push((node.left, depth + 1))
            if node.right is not None:
                stack.push((node.right, depth + 1))
        return best

    def __len__(self):
        return self._size
