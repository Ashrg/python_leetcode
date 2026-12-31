"""
嵌入器模块 — 可插拔 EmbeddingProvider

为检索记忆提供"稠密向量(语义检索)"的嵌入后端:
- BgeEmbedder   : 本地 BGE 小模型(modelscope 下载 + transformers + torch),真语义
- TfidfEmbedder : 纯 Python TF-IDF 向量(jieba + numpy),零依赖降级兜底

工厂 get_embedder() 按配置选择:BGE 优先,不可用时自动降级到 TF-IDF,
保证主流程(检索/压缩/长期记忆)不因模型缺失而中断。

统一接口:
    name / dim / available()
    embed(texts)         -> np.ndarray 形状 (n, dim),已 L2 归一化
    embed_query(text)    -> np.ndarray 形状 (1, dim)
    fit(docs)            -> 可选:TF-IDF 需要先喂语料建词表,BGE 为 no-op
"""

from abc import ABC, abstractmethod
import hashlib
import logging
import threading
from typing import Optional

import jieba
import numpy as np

logger = logging.getLogger(__name__)

# BGE 检索查询指令前缀(训练约定:查询加、文档不加)
BGE_QUERY_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："


class EmbeddingProvider(ABC):
    """嵌入器统一接口。"""

    name: str = "base"

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray:
        """把一批文本编码为向量矩阵,已 L2 归一化。"""
        ...

    @abstractmethod
    def embed_query(self, text: str) -> np.ndarray:
        """把一条检索查询编码为向量(查询端可能带指令前缀)。"""
        ...

    @abstractmethod
    def available(self) -> bool:
        """后端是否可用(模型加载成功?)。"""
        ...

    def fit(self, docs: list[str]) -> None:
        """喂语料(部分后端需要,如 TF-IDF 建词表)。默认为 no-op。"""
        ...

    @property
    def dim(self) -> int:
        """向量维度。"""
        raise NotImplementedError


# --------------------------------------------------------------------------- #
# BGE 小模型(真语义,默认)
# --------------------------------------------------------------------------- #

class BgeEmbedder(EmbeddingProvider):
    """本地 BGE 小模型嵌入器。

    懒加载:首次 embed 时才下载并加载模型(modelscope 缓存后离线可用)。
    加载失败时 available() 返回 False,由工厂降级到 TF-IDF。
    """

    name = "BgeEmbedder"

    def __init__(
        self,
        model_id: str = "AI-ModelScope/bge-small-zh-v1.5",
        dim: int = 512,
        max_tokens: int = 512,
        batch_size: int = 32,
    ) -> None:
        self.model_id = model_id
        self._dim = dim
        self.max_tokens = max_tokens
        self.batch_size = batch_size
        self._tokenizer = None
        self._model = None
        self._load_error: Optional[str] = None

    # ---- 懒加载 ----

    def _load(self) -> bool:
        """下载并加载模型,只执行一次。成功返回 True。"""
        if self._model is not None:
            return True
        if self._load_error:
            return False

        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
            from modelscope import snapshot_download

            # 1) 从 ModelScope 下载(幂等:已有缓存则跳过)
            local_dir = snapshot_download(self.model_id)

            # 2) 加载 tokenizer + 模型
            self._tokenizer = AutoTokenizer.from_pretrained(local_dir)
            self._model = AutoModel.from_pretrained(local_dir).eval()

            # 3) 依据实际输出维度校准配置(个别 repo 维度可能与默认不同)
            with torch.no_grad():
                probe = self._tokenizer(
                    "测试", return_tensors="pt",
                    truncation=True, max_length=self.max_tokens,
                )
                self._dim = self._model(**probe).last_hidden_state.shape[-1]

            self._tokenizer  # keep reference
            return True

        except Exception as e:  # noqa: BLE001 — 任何加载失败都降级,不中断主流程
            self._load_error = (
                f"BGE 加载失败({type(e).__name__}: {e}),已降级到 TF-IDF 嵌入。"
            )
            return False

    # ---- 编码 ----

    def _encode(self, texts: list[str]) -> np.ndarray:
        import torch
        import torch.nn.functional as F

        vecs = []
        for i in range(0, len(texts), self.batch_size):
            chunk = texts[i:i + self.batch_size]
            enc = self._tokenizer(
                chunk, padding=True, truncation=True,
                max_length=self.max_tokens, return_tensors="pt",
            )
            with torch.no_grad():
                out = self._model(**enc)
            # [CLS] token 输出 + L2 归一化
            emb = F.normalize(out.last_hidden_state[:, 0], p=2, dim=1)
            vecs.append(emb.cpu().numpy().astype(np.float32))
        return np.vstack(vecs) if vecs else np.zeros((0, self._dim), dtype=np.float32)

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self._dim), dtype=np.float32)
        if not self._load():
            raise RuntimeError(self._load_error or "BGE 未就绪")
        return self._encode(texts)

    def embed_query(self, text: str) -> np.ndarray:
        # 查询端加 BGE 指令前缀(训练约定),文档端不加
        return self.embed([BGE_QUERY_INSTRUCTION + text])

    def available(self) -> bool:
        if self._model is None and not self._load_error:
            return self._load()
        return self._model is not None

    @property
    def dim(self) -> int:
        return self._dim


# --------------------------------------------------------------------------- #
# 纯 Python TF-IDF(零依赖降级)
# --------------------------------------------------------------------------- #

class TfidfEmbedder(EmbeddingProvider):
    """纯 Python 固定维度 Feature Hashing TF-IDF 向量嵌入器（零依赖降级）。

    采用确定性 blake2b 哈希分桶 + 符号投影（固定 dim=512），彻底解决跨进程重启后
    词表维度漂移导致历史 SQLite 向量无法检索的问题；同时通过 fit(docs) 平滑校准 IDF 权重。
    """

    name = "TfidfEmbedder"

    def __init__(self, dim: int = 512) -> None:
        self._dim = max(64, int(dim))
        self._idf_map: dict[str, float] = {}
        self._default_idf: float = 1.0
        self._fitted = False

    # ---- 统计 IDF（不影响固定维度与哈希桶映射）----

    def fit(self, docs: list[str]) -> None:
        """统计语料 IDF 权重；未见词回退到 _default_idf，维度始终恒定为 self._dim。"""
        doc_freq: dict[str, int] = {}
        n_docs = 0
        for doc in docs:
            if not doc or not doc.strip():
                continue
            n_docs += 1
            for w in set(self._segment(doc)):
                doc_freq[w] = doc_freq.get(w, 0) + 1

        effective_n = max(1, n_docs)
        self._idf_map = {
            w: float(np.log((1 + effective_n) / (1 + df)) + 1.0)
            for w, df in doc_freq.items()
        }
        self._default_idf = float(np.log((1 + effective_n) / 1.0) + 1.0)
        self._fitted = True

    @staticmethod
    def _segment(text: str) -> list[str]:
        words = [w.strip() for w in jieba.cut(text) if w.strip()]
        # 过滤单字符纯符号(如 '_'、空格),保留有信息量的词
        return [w for w in words if len(w) > 1 or (len(w) == 1 and "\u4e00" <= w <= "\u9fff")]

    def _hash_bucket_and_sign(self, token: str) -> tuple[int, float]:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        bucket = val % self._dim
        sign = 1.0 if ((val >> 63) & 1) == 0 else -1.0
        return bucket, sign

    def _to_vector(self, text: str) -> np.ndarray:
        vec = np.zeros(self._dim, dtype=np.float32)
        words = self._segment(text)
        if not words:
            return vec
        n = float(len(words))
        for w in words:
            bucket, sign = self._hash_bucket_and_sign(w)
            idf = self._idf_map.get(w, self._default_idf)
            vec[bucket] += sign * (idf / n)
        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec /= norm
        return vec

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self._dim), dtype=np.float32)
        return np.vstack([self._to_vector(t) for t in texts]).astype(np.float32)

    def embed_query(self, text: str) -> np.ndarray:
        # 词面匹配:查询端无需特殊前缀
        return self.embed([text])

    def available(self) -> bool:
        return True  # 纯计算,永远可用

    @property
    def dim(self) -> int:
        return self._dim


class LazyAutoEmbedder(EmbeddingProvider):
    """真正懒加载的自动嵌入器代理：启动时不加载 PyTorch/BGE，首次实际使用时再探测并降级。"""

    def __init__(self, bge: BgeEmbedder, fallback_dim: int = 512) -> None:
        self._bge = bge
        self._fallback_dim = fallback_dim
        self._resolved: Optional[EmbeddingProvider] = None
        self._pending_docs: list[str] = []
        self._lock = threading.Lock()

    def _ensure_resolved(self) -> EmbeddingProvider:
        if self._resolved is not None:
            return self._resolved
        with self._lock:
            if self._resolved is not None:
                return self._resolved
            if self._bge.available():
                logger.info(
                    "使用 BGE 语义嵌入: %s (dim=%d)",
                    self._bge.model_id,
                    self._bge.dim,
                )
                self._resolved = self._bge
            else:
                logger.warning(
                    "%s",
                    self._bge._load_error or "BGE 不可用，已降级到 TF-IDF 嵌入。",
                )
                fallback = TfidfEmbedder(dim=self._fallback_dim)
                if self._pending_docs:
                    fallback.fit(self._pending_docs)
                self._resolved = fallback
            self._pending_docs.clear()
            return self._resolved

    @property
    def name(self) -> str:  # type: ignore[override]
        return self._ensure_resolved().name

    def fit(self, docs: list[str]) -> None:
        with self._lock:
            if self._resolved is not None:
                self._resolved.fit(docs)
            else:
                self._pending_docs = list(docs)

    def available(self) -> bool:
        return self._ensure_resolved().available()

    def embed(self, texts: list[str]) -> np.ndarray:
        return self._ensure_resolved().embed(texts)

    def embed_query(self, text: str) -> np.ndarray:
        return self._ensure_resolved().embed_query(text)

    @property
    def dim(self) -> int:
        return self._ensure_resolved().dim


# --------------------------------------------------------------------------- #
# 工厂
# --------------------------------------------------------------------------- #

def get_embedder(cfg: Optional[dict] = None) -> EmbeddingProvider:
    """按配置选择嵌入器（禁止直接 print 污染 --json stdout，BGE 改为首次使用时懒加载）。

    cfg 可用键:
        backend        : "bge" | "tfidf" | "auto"(默认 "auto")
        model_id       : ModelScope 上的 BGE repo id
        dim            : 期望维度
        max_tokens     : 单条文本最大 token
    规则:
        - "tfidf": 直接用固定维度 Feature Hashing TF-IDF
        - "bge" / "auto": 返回 LazyAutoEmbedder，首次检索/嵌入时才探测 BGE 并按需降级
    """
    cfg = cfg or {}
    backend = (cfg.get("backend") or "auto").lower()
    dim = int(cfg.get("dim", 512))

    if backend == "tfidf":
        return TfidfEmbedder(dim=dim)

    if backend not in ("bge", "auto"):
        logger.warning("未知嵌入 backend='%s'，已回落 auto。", backend)

    bge = BgeEmbedder(
        model_id=cfg.get("model_id", "AI-ModelScope/bge-small-zh-v1.5"),
        dim=dim,
        max_tokens=int(cfg.get("max_tokens", 512)),
    )
    return LazyAutoEmbedder(bge=bge, fallback_dim=dim)
