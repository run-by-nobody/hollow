"""B-tree index: (key values, rowid) entries kept sorted in pages of the file.

A B+tree. Leaves hold every entry and are chained left to right; interior pages
hold separators and child page numbers. The root page never moves: when it
splits, its content goes to two new pages and the root becomes their parent, so
the catalogue never has to change on INSERT.

Order is SQLite's: NULL < numbers (INTEGER and REAL compared by value) < TEXT
(by code point, the same order as BINARY on UTF-8) < BLOB (by bytes). Ties are
broken by rowid, so every entry is unique and a delete finds exactly its own.

Page formats are in team/STORAGE.md. No rebalancing on delete: a leaf may
become empty and stays in the chain; its pages come back on drop.

Two things keep lookups short. A leaf split falls between two keys, not inside
the entries of one key, whenever both halves still fit: the rows of one value
are then read from one leaf. And the tree remembers the leaf where the last
lookup began: fetching rows by rowid, or probing an index with the keys of a
join, asks for neighbours again and again, and skips the walk from the root.
"""
import struct
from bisect import bisect_left, bisect_right, insort

from .errors import StorageError
from .record import decode_row, encode_row

PAGE_LEAF = 3
PAGE_INTERIOR = 4

# type B | entry count H | next leaf (leaf) or rightmost child (interior) I
_NODE_HEAD = struct.Struct(">BHI")
NODE_HEAD = _NODE_HEAD.size        # 7
_LEN = struct.Struct(">H")
_CHILD = struct.Struct(">I")


def sort_key(value):
    """The place of one SQL value in SQLite's order, as something Python can compare."""
    if value is None:
        return (0, 0)
    if isinstance(value, (bool, int, float)):
        return (1, value)
    if isinstance(value, str):
        return (2, value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return (3, bytes(value))
    raise StorageError("cannot index a value of type %s" % type(value).__name__)


def entry_key(values, rowid):
    return tuple(sort_key(v) for v in values) + (rowid,)


class _Node:
    __slots__ = ("leaf", "entries", "children", "link", "size")

    def __init__(self, leaf, entries, children, link):
        self.leaf = leaf
        self.entries = entries      # list of (skey, raw record), sorted by skey
        self.children = children    # interior: len(entries) + 1 page numbers
        self.link = link            # leaf: next leaf page, 0 = last
        per = 2 if leaf else 2 + 4
        self.size = NODE_HEAD + sum(per + len(raw) for _, raw in entries)


class BTree:
    def __init__(self, pager, root):
        self.pager = pager
        self.root = root
        self._nodes = {}            # page number -> _Node, decoded once
        self._last_leaf = 0         # page where the last lookup began, 0 = none
        per_entry = (pager.page_size - NODE_HEAD) // 4
        self.max_entry = per_entry - 6     # so that a page always holds 4 entries

    @classmethod
    def create(cls, pager):
        page_no = pager.allocate()
        tree = cls(pager, page_no)
        tree._write(page_no, _Node(True, [], None, 0))
        return tree

    # -- pages <-> nodes ------------------------------------------------
    def _node(self, page_no):
        node = self._nodes.get(page_no)
        if node is not None:
            return node
        page = self.pager.read(page_no)
        kind, count, link = _NODE_HEAD.unpack_from(page, 0)
        if kind not in (PAGE_LEAF, PAGE_INTERIOR):
            raise StorageError("corrupt index: page %d is not a B-tree page" % page_no)
        leaf = kind == PAGE_LEAF
        pos = NODE_HEAD
        entries, children = [], None if leaf else []
        try:
            for _ in range(count):
                if not leaf:
                    children.append(_CHILD.unpack_from(page, pos)[0])
                    pos += 4
                (size,) = _LEN.unpack_from(page, pos)
                pos += 2
                raw = bytes(page[pos:pos + size])
                pos += size
                values = decode_row(raw)
                entries.append((entry_key(values[:-1], values[-1]), raw))
        except struct.error:
            raise StorageError("corrupt index: page %d is cut short" % page_no)
        if not leaf:
            children.append(link)
            link = 0
        node = _Node(leaf, entries, children, link)
        self._nodes[page_no] = node
        return node

    def _write(self, page_no, node):
        parts = []
        if node.leaf:
            parts.append(_NODE_HEAD.pack(PAGE_LEAF, len(node.entries), node.link))
            for _, raw in node.entries:
                parts.append(_LEN.pack(len(raw)))
                parts.append(raw)
        else:
            parts.append(_NODE_HEAD.pack(PAGE_INTERIOR, len(node.entries), node.children[-1]))
            for child, (_, raw) in zip(node.children, node.entries):
                parts.append(_CHILD.pack(child))
                parts.append(_LEN.pack(len(raw)))
                parts.append(raw)
        data = b"".join(parts)
        if len(data) > self.pager.page_size:
            raise StorageError("internal: B-tree node of %d bytes does not fit" % len(data))
        page = self.pager.read(page_no)
        page[:] = data + bytes(self.pager.page_size - len(data))
        self.pager.mark_dirty(page_no)
        self._nodes[page_no] = node

    # -- insert ---------------------------------------------------------
    def insert(self, values, rowid):
        skey = entry_key(values, rowid)
        raw = encode_row(tuple(values) + (rowid,))
        if len(raw) > self.max_entry:
            raise StorageError("index key too large: %d bytes, at most %d"
                               % (len(raw), self.max_entry))
        path = []
        page_no = self.root
        node = self._node(page_no)
        while not node.leaf:
            i = bisect_right(node.entries, skey, key=lambda e: e[0])
            path.append((page_no, node, i))
            page_no = node.children[i]
            node = self._node(page_no)
        i = bisect_left(node.entries, skey, key=lambda e: e[0])
        if i < len(node.entries) and node.entries[i][0] == skey:
            raise StorageError("index entry already exists")
        node.entries.insert(i, (skey, raw))
        node.size += 2 + len(raw)
        if node.size <= self.pager.page_size:
            self._leaf_splice(page_no, node, i, 2 + len(raw), raw)
        else:
            self._settle(page_no, node, path)

    def _leaf_splice(self, page_no, node, i, k, raw=None):
        """Change one entry of a leaf in place, without writing the whole page again.

        node already holds the change; raw is the entry added at i (None: the
        entry of k bytes at i was removed). Rowids only grow, so the rowid map of
        a table almost always appends at the end: no byte moves at all then."""
        page = self.pager.read(page_no)
        if raw is not None and i == len(node.entries) - 1:
            off = node.size - k
        else:
            off = NODE_HEAD + sum(2 + len(r) for _, r in node.entries[:i])
        if raw is not None:
            old = node.size - k
            page[off + k:node.size] = page[off:old]
            page[off:off + k] = _LEN.pack(len(raw)) + raw
        else:
            old = node.size + k
            page[off:node.size] = page[off + k:old]
            page[node.size:old] = bytes(k)
        _NODE_HEAD.pack_into(page, 0, PAGE_LEAF, len(node.entries), node.link)
        self.pager.mark_dirty(page_no)

    def _settle(self, page_no, node, path):
        """Write the node, splitting it (and its parents) when it overflows."""
        while node.size > self.pager.page_size:
            left, sep, right = self._split(node, self.pager.page_size)
            if page_no == self.root:
                lp, rp = self.pager.allocate(), self.pager.allocate()
                if left.leaf:
                    left.link = rp
                self._write(lp, left)
                self._write(rp, right)
                self._write(page_no, _Node(False, [sep], [lp, rp], 0))
                return
            rp = self.pager.allocate()
            if left.leaf:
                left.link = rp
            self._write(page_no, left)
            self._write(rp, right)
            page_no, node, i = path.pop()
            node.entries.insert(i, sep)
            node.children.insert(i + 1, rp)
            node.size += 6 + len(sep[1])
        self._write(page_no, node)

    @staticmethod
    def _between_keys(entries, cut, room):
        """The cut nearest to `cut` that does not separate two entries of one key.

        Entries of one key differ only by rowid. A cut is kept only if both halves
        fit in a page of `room` bytes; when no such cut exists (one key fills the
        page) the cut stays where it was."""
        if entries[cut - 1][0][:-1] != entries[cut][0][:-1]:
            return cut
        before = [NODE_HEAD]
        for _, raw in entries:
            before.append(before[-1] + 2 + len(raw))
        total = before[-1]
        last = len(entries) - 2
        for step in range(1, len(entries)):
            for c in (cut - step, cut + step):
                if c < 1 or c > last or entries[c - 1][0][:-1] == entries[c][0][:-1]:
                    continue
                if before[c] <= room and NODE_HEAD + total - before[c] <= room:
                    return c
        return cut

    @staticmethod
    def _split(node, room):
        half = node.size // 2
        acc, cut = NODE_HEAD, 0
        per = 2 if node.leaf else 6
        for cut, (_, raw) in enumerate(node.entries):
            acc += per + len(raw)
            if acc >= half:
                break
        cut = max(1, min(cut, len(node.entries) - 2))
        if node.leaf:
            cut = BTree._between_keys(node.entries, cut, room)
            # the right leaf starts at entries[cut]; its first key is the separator
            right = _Node(True, node.entries[cut:], None, node.link)
            left = _Node(True, node.entries[:cut], None, 0)
            return left, node.entries[cut], right
        sep = node.entries[cut]
        left = _Node(False, node.entries[:cut], node.children[:cut + 1], 0)
        right = _Node(False, node.entries[cut + 1:], node.children[cut + 1:], 0)
        return left, sep, right

    # -- delete ---------------------------------------------------------
    def delete(self, values, rowid):
        skey = entry_key(values, rowid)
        page_no = self.root
        node = self._node(page_no)
        while not node.leaf:
            page_no = node.children[bisect_right(node.entries, skey, key=lambda e: e[0])]
            node = self._node(page_no)
        i = bisect_left(node.entries, skey, key=lambda e: e[0])
        if i == len(node.entries) or node.entries[i][0] != skey:
            raise StorageError("index entry not found")
        _, raw = node.entries.pop(i)
        node.size -= 2 + len(raw)
        self._leaf_splice(page_no, node, i, 2 + len(raw))

    # -- read -----------------------------------------------------------
    def _leaf_from(self, low):
        """(leaf page, position) of the first entry whose prefix is >= low."""
        n = len(low)
        node = self._nodes.get(self._last_leaf)
        if node is not None and node.leaf and node.entries and n == len(node.entries[0][0]) - 1:
            # A whole key, and it lies inside the leaf of the last lookup: no walk.
            # Only when the leaf starts with a STRICTLY smaller key: then no entry of
            # this key can sit in an earlier leaf. A leaf that starts with the key
            # itself may be the second half of a key cut across leaves (a value too
            # big for one page still splits), so it must walk from the root.
            if node.entries[0][0][:n] < low <= node.entries[-1][0][:n]:
                return node, bisect_left(node.entries, low, key=lambda e: e[0][:n])
        page_no = self.root
        node = self._node(page_no)
        while not node.leaf:
            page_no = node.children[bisect_left(node.entries, low, key=lambda e: e[0][:n])]
            node = self._node(page_no)
        i = bisect_left(node.entries, low, key=lambda e: e[0][:n])
        if i < len(node.entries):
            self._last_leaf = page_no      # the lookup really begins in this leaf
        return node, i

    def range(self, low=None, high=None, low_open=False, high_open=False):
        """Rowids of the entries between low and high, in index order.

        low and high are tuples of values, a prefix of the indexed columns, or None
        for no bound. Compared in SQLite's order, without any type conversion:
        affinity is the caller's business.
        """
        for skey in self.keys(low, high, low_open, high_open):
            yield skey[-1]

    def keys(self, low=None, high=None, low_open=False, high_open=False):
        """Like range, but each entry as its sort key: (sort_key(v) per value..., rowid)."""
        if low is not None:
            lk = tuple(sort_key(v) for v in low)
            node, i = self._leaf_from(lk)
        else:
            lk = None
            node = self._node(self.root)
            while not node.leaf:
                node = self._node(node.children[0])
            i = 0
        hk = tuple(sort_key(v) for v in high) if high is not None else None
        hn = len(hk) if hk is not None else 0
        ln = len(lk) if lk is not None else 0
        while True:
            entries = node.entries
            while i < len(entries):
                skey = entries[i][0]
                if lk is not None and low_open and skey[:ln] == lk:
                    i += 1
                    continue
                if hk is not None:
                    head = skey[:hn]
                    if head > hk or (high_open and head == hk):
                        return
                yield skey
                i += 1
            if not node.link:
                return
            node = self._node(node.link)
            i = 0

    def seek(self, key):
        """Rowids of the entries whose first len(key) values equal key, by rowid order of the index."""
        key = tuple(key)
        return self.range(key, key)

    def last(self):
        """The sort key of the greatest entry, or None for an empty tree.

        Leaves emptied by deletes stay in place (no rebalancing), so this walks
        from the right and steps back over empty subtrees."""
        def walk(page_no):
            node = self._node(page_no)
            if node.leaf:
                return node.entries[-1][0] if node.entries else None
            for child in reversed(node.children):
                found = walk(child)
                if found is not None:
                    return found
            return None
        return walk(self.root)

    # -- whole tree -----------------------------------------------------
    def pages(self):
        out, todo = [], [self.root]
        while todo:
            page_no = todo.pop()
            out.append(page_no)
            node = self._node(page_no)
            if not node.leaf:
                todo.extend(node.children)
        return out

    def destroy(self):
        for page_no in self.pages():
            self.pager.free(page_no)
        self._nodes = {}
        self._last_leaf = 0

    def check(self):
        """Walk the whole tree; raise StorageError if an order or a link is wrong. Returns the entry count."""
        leaves = []

        def walk(page_no, lo, hi, depth):
            node = self._node(page_no)
            keys = [k for k, _ in node.entries]
            if keys != sorted(keys) or len(set(keys)) != len(keys):
                raise StorageError("index page %d is out of order" % page_no)
            if keys and ((lo is not None and keys[0] < lo) or (hi is not None and keys[-1] >= hi)):
                raise StorageError("index page %d holds a key outside its parent's range" % page_no)
            if node.leaf:
                leaves.append((page_no, depth))
                return len(keys)
            if len(node.children) != len(keys) + 1:
                raise StorageError("index page %d has the wrong number of children" % page_no)
            bounds = [lo] + keys + [hi]
            return sum(walk(c, bounds[j], bounds[j + 1], depth + 1)
                       for j, c in enumerate(node.children))

        total = walk(self.root, None, None, 0)
        if len({d for _, d in leaves}) > 1:
            raise StorageError("index leaves are not all at the same depth")
        for (a, _), (b, _) in zip(leaves, leaves[1:]):
            if self._node(a).link != b:
                raise StorageError("index leaf %d does not link to %d" % (a, b))
        if leaves and self._node(leaves[-1][0]).link != 0:
            raise StorageError("last index leaf links somewhere")
        return total
