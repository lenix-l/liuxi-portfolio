"""检索服务：在用户有权限的文档库内做轻量 TF-IDF 余弦相似度检索。

实现不依赖向量数据库，中文按字符 bigram、英文按单词切分，适合中小规模（百份级）部门文档；
需要语义召回时可在同一接口后替换为 embedding + 向量索引。
"""
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence, Set

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document


@dataclass
class Hit:
    doc_id: int
    kb_id: int
    title: str
    content: str
    score: float


def tokenize(text: str) -> List[str]:
    text = (text or "").lower()
    tokens: List[str] = []
    for word in re.findall(r"[a-z0-9_]+", text):
        tokens.append(word)
    for segment in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(segment) == 1:
            tokens.append(segment)
        else:
            tokens.extend(segment[i : i + 2] for i in range(len(segment) - 1))
    return tokens


class Retriever:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _load_documents(self, kb_ids: Set[int]) -> Sequence[Document]:
        if not kb_ids:
            return []
        return self.db.scalars(select(Document).where(Document.kb_id.in_(kb_ids))).all()

    def search(self, query: str, kb_ids: Set[int], top_k: int = 3) -> List[Hit]:
        """只在传入的 kb_ids 范围内检索，调用方必须先用权限服务计算 kb_ids。"""
        docs = self._load_documents(kb_ids)
        if not docs:
            return []
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        query_tf = Counter(query_tokens)
        total_docs = len(docs)
        df: Dict[str, int] = {}
        doc_tokens = {}
        for doc in docs:
            tokens = tokenize(doc.title + " " + doc.content)
            doc_tokens[doc.id] = tokens
            for token in set(tokens):
                df[token] = df.get(token, 0) + 1

        def idf(token: str) -> float:
            return math.log((total_docs + 1) / (df.get(token, 0) + 1)) + 1.0

        def vector(tf: Counter) -> Dict[str, float]:
            vec = {t: (1 + math.log(c)) * idf(t) for t, c in tf.items() if c > 0}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            return {t: v / norm for t, v in vec.items()}

        query_vec = vector(query_tf)
        hits: List[Hit] = []
        for doc in docs:
            doc_vec = vector(Counter(doc_tokens[doc.id]))
            score = sum(w * doc_vec.get(t, 0.0) for t, w in query_vec.items())
            if score > 0:
                hits.append(Hit(doc_id=doc.id, kb_id=doc.kb_id, title=doc.title, content=doc.content, score=round(score, 4)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]
