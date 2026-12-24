"""
211. 添加与搜索单词 - 数据结构设计
中等
请你设计一个数据结构，支持 添加新单词 和 查找字符串是否与任何先前添加的字符串匹配 。

实现词典类 WordDictionary ：
- WordDictionary() 初始化词典对象
- void addWord(word) 将 word 添加到数据结构中，之后可以对它进行匹配
- bool search(word) 如果数据结构中存在字符串与 word 匹配，则返回 true ；否则，返回 false 。word 中可能包含一些 '.' ，每个 . 都可以表示任何一个字母。

示例：
输入：
["WordDictionary","addWord","addWord","addWord","search","search","search","search"]
[[],["bad"],["dad"],["mad"],["pad"],["bad"],[".ad"],["b.."]]
输出：
[null,null,null,null,false,true,true,true]

提示：
1 <= word.length <= 25
addWord 中的 word 由小写英文字母组成
search 中的 word 由 '.' 或小写英文字母组成
最多调用 10^4 次 addWord 和 search
"""

from collections import defaultdict


# 解法一：Trie + 通配符 DFS（共享前缀省空间，无通配符时严格 O(L)）
class WordDictionary:
    def __init__(self):
        self.root = {}

    def addWord(self, word: str) -> None:
        node = self.root
        for ch in word:
            node = node.setdefault(ch, {})
        node["#"] = True

    def search(self, word: str) -> bool:
        n = len(word)

        def dfs(idx: int, node: dict) -> bool:
            if idx == n:
                return "#" in node
            ch = word[idx]
            if ch == ".":
                return any(
                    k != "#" and dfs(idx + 1, nxt)
                    for k, nxt in node.items()
                )
            return ch in node and dfs(idx + 1, node[ch])

        return dfs(0, self.root)


# 解法二：按长度分桶集合（精确查询 O(1)，含通配符时仅扫同长度桶，极多 '.' 时更稳健）
class WordDictionaryByLen:
    def __init__(self):
        self.buckets = defaultdict(set)

    def addWord(self, word: str) -> None:
        self.buckets[len(word)].add(word)

    def search(self, word: str) -> bool:
        cand = self.buckets.get(len(word))
        if not cand:
            return False
        if "." not in word:
            return word in cand
        # 只取出非通配符下标做比对
        checks = [(i, ch) for i, ch in enumerate(word) if ch != "."]
        return any(all(w[i] == ch for i, ch in checks) for w in cand)
