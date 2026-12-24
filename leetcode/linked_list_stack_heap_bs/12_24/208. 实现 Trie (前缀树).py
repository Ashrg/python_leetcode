"""
208. 实现 Trie (前缀树)
中等
Trie（发音类似 "try"）或者说 前缀树 是一种树形数据结构，用于高效地存储和检索字符串数据集中的键。这一数据结构有相当多的应用情景，例如自动补全和拼写检查。

请你实现 Trie 类：
- Trie() 初始化前缀树对象。
- void insert(String word) 向前缀树中插入字符串 word 。
- boolean search(String word) 如果字符串 word 在前缀树中，返回 true（即，在检索之前已经插入）；否则，返回 false 。
- boolean startsWith(String prefix) 如果之前已经插入的字符串 word 的前缀之一为 prefix ，返回 true ；否则，返回 false 。

示例：
输入
["Trie", "insert", "search", "search", "startsWith", "insert", "search"]
[[], ["apple"], ["apple"], ["app"], ["app"], ["app"], ["app"]]
输出
[null, null, true, false, true, null, true]

提示：
1 <= word.length, prefix.length <= 2000
word 和 prefix 仅由小写英文字母组成
insert、search 和 startsWith 调用次数 总计 不超过 3 * 10^4 次
"""


# 解法一：字典子节点实现（简洁省内存，支持任意字符集，单次操作时间 O(L)）
class Trie:
    def __init__(self):
        self.root = {}

    def insert(self, word: str) -> None:
        node = self.root
        for ch in word:
            node = node.setdefault(ch, {})
        node["#"] = True

    def _find(self, prefix: str):
        node = self.root
        for ch in prefix:
            if ch not in node:
                return None
            node = node[ch]
        return node

    def search(self, word: str) -> bool:
        node = self._find(word)
        return node is not None and "#" in node

    def startsWith(self, prefix: str) -> bool:
        return self._find(prefix) is not None


# 解法二：定长 26 叉数组节点实现（贴近 C++/Java 工程模板，无哈希开销，单次操作时间 O(L)）
class _TrieNode:
    __slots__ = ("children", "is_end")

    def __init__(self):
        self.children = [None] * 26
        self.is_end = False


class TrieArray:
    def __init__(self):
        self.root = _TrieNode()

    def insert(self, word: str) -> None:
        node = self.root
        for ch in word:
            idx = ord(ch) - 97
            if node.children[idx] is None:
                node.children[idx] = _TrieNode()
            node = node.children[idx]
        node.is_end = True

    def _find(self, prefix: str):
        node = self.root
        for ch in prefix:
            idx = ord(ch) - 97
            if node.children[idx] is None:
                return None
            node = node.children[idx]
        return node

    def search(self, word: str) -> bool:
        node = self._find(word)
        return node is not None and node.is_end

    def startsWith(self, prefix: str) -> bool:
        return self._find(prefix) is not None
