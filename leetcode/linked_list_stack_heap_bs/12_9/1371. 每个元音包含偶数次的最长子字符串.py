""" 
"""

class Solution:
    def findTheLongestSubstring(self, s: str) -> int:
        vowels = {'a': 0, 'e': 1, 'i': 2, 'o': 3, 'u': 4}
        pos = {0: -1}
        mask = ans = 0
        for i, ch in enumerate(s):
            if ch in vowels:
                mask ^= 1 << vowels[ch]
            if mask in pos:
                ans = max(ans, i - pos[mask])
            else:
                pos[mask] = i
        return ans