"""
355. 设计推特
中等
设计一个简化版的推特(Twitter)，可以让用户实现发送推文，关注/取消关注其他用户，能够看见关注人（包括自己）的最近 10 条推文。

实现 Twitter 类：
- Twitter() 初始化简易版推特对象
- void postTweet(int userId, int tweetId) 根据给定的 tweetId 和 userId 创建一条新推文。每次调用此函数都会使用一个不同的 tweetId 。
- List<Integer> getNewsFeed(int userId) 检索当前用户新闻推送中最近 10 条推文的 ID 。新闻推送中的每一项都必须是由用户关注的人或者是用户自己发布的推文。推文必须 按照时间顺序由最近到最远排序 。
- void follow(int followerId, int followeeId) ID 为 followerId 的用户开始关注 ID 为 followeeId 的用户。
- void unfollow(int followerId, int followeeId) ID 为 followerId 的用户不再关注 ID 为 followeeId 的用户。

示例：
输入
["Twitter", "postTweet", "getNewsFeed", "follow", "postTweet", "getNewsFeed", "unfollow", "getNewsFeed"]
[[], [1, 5], [1], [1, 2], [2, 6], [1], [1, 2], [1]]
输出
[null, null, [5], null, null, [6, 5], null, [5]]

提示：
1 <= userId, followerId, followeeId <= 500
0 <= tweetId <= 10^4
所有推特的 ID 都互不相同
postTweet、getNewsFeed、follow 和 unfollow 方法最多调用 3 * 10^4 次
用户不能关注自己
"""

from collections import defaultdict
import heapq
from typing import List


# 解法一：拉模式（Fan-out on Read）+ 推文数组 + K 路归并最大堆（post O(1)，feed O(F + 10 log F)）
class Twitter:
    def __init__(self):
        self.time = 0
        self.tweets = defaultdict(list)     # userId -> [(time, tweetId), ...]
        self.following = defaultdict(set)   # userId -> set of followeeIds

    def postTweet(self, userId: int, tweetId: int) -> None:
        self.time += 1
        self.tweets[userId].append((self.time, tweetId))

    def getNewsFeed(self, userId: int) -> List[int]:
        users = self.following[userId] | {userId}
        h = []
        for u in users:
            tw = self.tweets.get(u)
            if tw:
                idx = len(tw) - 1
                t, tid = tw[idx]
                h.append((-t, tid, u, idx))
        heapq.heapify(h)

        ans = []
        while h and len(ans) < 10:
            _, tid, u, idx = heapq.heappop(h)
            ans.append(tid)
            if idx > 0:
                t, prev_tid = self.tweets[u][idx - 1]
                heapq.heappush(h, (-t, prev_tid, u, idx - 1))
        return ans

    def follow(self, followerId: int, followeeId: int) -> None:
        if followerId != followeeId:
            self.following[followerId].add(followeeId)

    def unfollow(self, followerId: int, followeeId: int) -> None:
        self.following[followerId].discard(followeeId)


# 解法二：头插单链表 + K 路归并最大堆（与“合并 K 个升序链表”同构，天然倒序无需维护下标）
class _TweetNode:
    __slots__ = ("time", "tid", "next")

    def __init__(self, time: int, tid: int, nxt=None):
        self.time = time
        self.tid = tid
        self.next = nxt


class TwitterLinkedList:
    def __init__(self):
        self.time = 0
        self.heads = {}
        self.following = defaultdict(set)

    def postTweet(self, userId: int, tweetId: int) -> None:
        self.time += 1
        self.heads[userId] = _TweetNode(self.time, tweetId, self.heads.get(userId))

    def getNewsFeed(self, userId: int) -> List[int]:
        users = self.following[userId] | {userId}
        # time 严格递增且唯一，不会触发 _TweetNode 比较
        h = []
        for u in users:
            head = self.heads.get(u)
            if head is not None:
                h.append((-head.time, head))
        heapq.heapify(h)

        ans = []
        while h and len(ans) < 10:
            _, node = heapq.heappop(h)
            ans.append(node.tid)
            if node.next is not None:
                heapq.heappush(h, (-node.next.time, node.next))
        return ans

    def follow(self, followerId: int, followeeId: int) -> None:
        if followerId != followeeId:
            self.following[followerId].add(followeeId)

    def unfollow(self, followerId: int, followeeId: int) -> None:
        self.following[followerId].discard(followeeId)
