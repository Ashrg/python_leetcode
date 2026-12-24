"""
1268. 搜索推荐系统
中等
给你一个产品数组 products 和一个字符串 searchWord ，products 数组中每个产品都是一个字符串。

请你设计一个推荐系统，在依次输入单词 searchWord 的每一个字母后，推荐 products 数组中前缀与 searchWord 相同的最多三个产品。如果前缀相同的可推荐产品超过三个，请按字典序返回最小的三个。

请你以二维列表的形式，返回在输入 searchWord 每个字母后相应的推荐产品的列表。

示例 1：
输入：products = ["mobile","mouse","moneypot","monitor","mousepad"], searchWord = "mouse"
输出：[
["mobile","moneypot","monitor"],
["mobile","moneypot","monitor"],
["mouse","mousepad"],
["mouse","mousepad"],
["mouse","mousepad"]
]

示例 2：
输入：products = ["havana"], searchWord = "havana"
输出：[["havana"],["havana"],["havana"],["havana"],["havana"],["havana"]]

示例 3：
输入：products = ["bags","baggage","banner","box","cloths"], searchWord = "bags"
输出：[["baggage","bags","banner"],["baggage","bags","banner"],["baggage","bags"],["bags"]]

提示：
1 <= products.length <= 1000
1 <= sum(products[i].length) <= 2 * 10^4
products[i] 中所有的字符都是小写英文字母。
1 <= searchWord.length <= 1000
searchWord 中所有字符都是小写英文字母。
"""

import bisect
from typing import List


# 解法一：排序 + 双指针收窄合法区间（离线单次查询最快，空间 O(1) 额外，时间 O(N log N * L + N + M)）
class Solution:
    def suggestedProducts(self, products: List[str], searchWord: str) -> List[List[str]]:
        products.sort()
        lo, hi = 0, len(products) - 1
        ans = []
        for i, ch in enumerate(searchWord):
            # 合法前缀区间在有序数组中单调收窄
            while lo <= hi and (len(products[lo]) <= i or products[lo][i] != ch):
                lo += 1
            while lo <= hi and (len(products[hi]) <= i or products[hi][i] != ch):
                hi -= 1
            ans.append(products[lo : min(lo + 3, hi + 1)])
        return ans


# 解法二：Trie 节点预存字典序 Top-3（词库固定、高频在线查询最优，单次查询 O(M)）
class SolutionTrie:
    def suggestedProducts(self, products: List[str], searchWord: str) -> List[List[str]]:
        products.sort()
        root = {}
        for word in products:
            node = root
            for ch in word:
                if ch not in node:
                    node[ch] = {"#": []}
                node = node[ch]
                if len(node["#"]) < 3:
                    node["#"].append(word)

        ans = []
        node = root
        for ch in searchWord:
            if node is not None and ch in node:
                node = node[ch]
                ans.append(node["#"])
            else:
                node = None
                ans.append([])
        return ans


# 解法三：排序 + 逐前缀二分查找（代码最直观，每次仅检查后 3 个元素）
class SolutionBinarySearch:
    def suggestedProducts(self, products: List[str], searchWord: str) -> List[List[str]]:
        products.sort()
        n = len(products)
        ans = []
        prefix = ""
        lo = 0
        for ch in searchWord:
            prefix += ch
            lo = bisect.bisect_left(products, prefix, lo)
            cur = []
            for j in range(lo, min(lo + 3, n)):
                if products[j].startswith(prefix):
                    cur.append(products[j])
                else:
                    break
            ans.append(cur)
        return ans
