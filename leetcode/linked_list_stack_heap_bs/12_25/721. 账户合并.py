"""
721. 账户合并
中等
给定一个列表 accounts，每个元素 accounts[i] 是一个字符串列表，其中第一个元素 accounts[i][0] 是 名称 (name)，其余元素是 emails 表示该账户的邮箱地址。

现在，我们想合并这些账户。如果两个账户都有一些共同的邮箱地址，则两个账户必定属于同一个人。请注意，即使两个账户具有相同的名称，它们也可能属于不同的人，因为人们可能具有相同的名称。一个人最初可以拥有任意数量的账户，但其所有账户都具有相同的名称。

合并账户后，按以下格式返回账户：每个账户的第一个元素是名称，其余元素是 按字符 ASCII 顺序排列 的邮箱地址。账户本身可以以 任意顺序 返回。

示例 1：
输入：accounts = [["John", "johnsmith@mail.com", "john00@mail.com"], ["John", "johnnybravo@mail.com"], ["John", "johnsmith@mail.com", "john_newyork@mail.com"], ["Mary", "mary@mail.com"]]
输出：[["John", 'john00@mail.com', 'john_newyork@mail.com', 'johnsmith@mail.com'], ["John", "johnnybravo@mail.com"], ["Mary", "mary@mail.com"]]

示例 2：
输入：accounts = [["Gabe","Gabe0@m.co","Gabe3@m.co","Gabe1@m.co"],["Kevin","Kevin3@m.co","Kevin5@m.co","Kevin0@m.co"],["Ethan","Ethan5@m.co","Ethan4@m.co","Ethan0@m.co"],["Hanzo","Hanzo3@m.co","Hanzo1@m.co","Hanzo0@m.co"],["Fern","Fern5@m.co","Fern1@m.co","Fern0@m.co"]]
输出：[["Ethan","Ethan0@m.co","Ethan4@m.co","Ethan5@m.co"],["Gabe","Gabe0@m.co","Gabe1@m.co","Gabe3@m.co"],["Hanzo","Hanzo0@m.co","Hanzo1@m.co","Hanzo3@m.co"],["Kevin","Kevin0@m.co","Kevin3@m.co","Kevin5@m.co"],["Fern","Fern0@m.co","Fern1@m.co","Fern5@m.co"]]

提示：
1 <= accounts.length <= 1000
2 <= accounts[i].length <= 10
1 <= accounts[i][j].length <= 30
accounts[i][0] 由英文字母组成
accounts[i][j] (for j > 0) 是有效的邮箱地址
"""

from collections import defaultdict
from typing import List


# 解法一：邮箱映射账户下标 + 并查集合并账户（代码最简洁，天然去重，时间 O(M log M)，空间 O(M)）
class Solution:
    def accountsMerge(self, accounts: List[List[str]]) -> List[List[str]]:
        n = len(accounts)
        parent = list(range(n))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        email_to_acc = {}
        for i, acc in enumerate(accounts):
            for email in acc[1:]:
                if email in email_to_acc:
                    parent[find(i)] = find(email_to_acc[email])
                else:
                    email_to_acc[email] = i

        # 按连通块根账户归集全部唯一邮箱
        groups = defaultdict(list)
        for email, acc_id in email_to_acc.items():
            groups[find(acc_id)].append(email)

        return [[accounts[root][0]] + sorted(emails) for root, emails in groups.items()]


# 解法二：邮箱星形建图 + DFS 搜连通块（无需并查集，时间 O(M log M)，空间 O(M)）
class SolutionDFS:
    def accountsMerge(self, accounts: List[List[str]]) -> List[List[str]]:
        adj = defaultdict(list)
        email_to_name = {}
        for acc in accounts:
            name, first = acc[0], acc[1]
            email_to_name[first] = name
            for email in acc[2:]:
                email_to_name[email] = name
                adj[first].append(email)
                adj[email].append(first)

        visited = set()
        ans = []
        for email, name in email_to_name.items():
            if email in visited:
                continue
            visited.add(email)
            stack = [email]
            comp = []
            while stack:
                u = stack.pop()
                comp.append(u)
                for v in adj[u]:
                    if v not in visited:
                        visited.add(v)
                        stack.append(v)
            ans.append([name] + sorted(comp))
        return ans
