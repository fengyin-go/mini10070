"""本机条款分类器：带标签样本的 TF-IDF 向量 + 余弦相似度，样本不足时弃权。

分类器不调用任何外部模型。语料由两部分组成：内置的条款类型样例，以及标注
样本台账里已经入集或已标注的复核样本。人工复核结论一旦写进样本台账，下一次
抽取就会把它当成新的标签样本参与检索，因此复核结果会真正回到抽取环节。
"""

from __future__ import annotations

from collections import Counter
from math import log, sqrt
import re

# 内置样例：每个条款类型给出几条典型表述，作为冷启动语料。
BUILTIN_SAMPLES: dict[str, list[str]] = {
    "违约责任": [
        "任何一方逾期履行的应当按日支付违约金",
        "违约方应当赔偿守约方因此遭受的全部损失",
        "逾期交付超过三十日的对方有权解除并要求赔偿",
        "违约金不足以弥补损失的应当补足差额",
    ],
    "保密义务": [
        "双方对合作过程中知悉的商业秘密负有保密义务",
        "保密期限自本合同终止之日起五年内有效",
        "未经书面同意不得向任何第三方披露技术资料",
        "保密信息仅限于履行本合同必要的人员知悉",
    ],
    "知识产权": [
        "因履行本合同产生的知识产权归甲方所有",
        "乙方保留其原有技术方案的著作权与专利权",
        "双方共同开发的成果由双方共同享有知识产权",
        "许可方授予被许可方在本合同范围内使用其商标",
    ],
    "付款条件": [
        "合同签订后十个工作日内支付首期款项",
        "验收合格并收到发票后三十日内结清尾款",
        "逾期付款的按日万分之五计收滞纳金",
        "付款以银行转账方式汇入指定账户",
    ],
    "争议解决": [
        "因本合同引起的争议双方协商不成的提交仲裁",
        "争议由合同签订地人民法院管辖",
        "争议解决期间双方应当继续履行无争议部分",
        "协商不成的任何一方可向对方所在地法院起诉",
    ],
    "解除终止": [
        "任何一方可提前三十日书面通知解除本合同",
        "合同期限届满自动终止不再续期",
        "一方破产或丧失履约能力的对方有权立即终止",
        "合同终止后双方应当在十五日内完成交接",
    ],
}

# 置信度门槛：最高分低于下限，或者与第二名差距过小，都视为无法判断。
MIN_SCORE = 0.18
MIN_MARGIN = 0.055


def tokens(text: str) -> Counter:
    """中文按双字切分，英文数字按整段切分。"""
    chunks = re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", (text or "").lower())
    return Counter(
        token
        for chunk in chunks
        for token in (
            [chunk]
            if chunk.isascii() or len(chunk) == 1
            else [chunk[index : index + 2] for index in range(len(chunk) - 1)]
        )
    )


def build_corpus(extra_samples=()) -> dict[str, str]:
    """样本原文 → 标签。后写入的复核样本覆盖同原文的旧标签。"""
    corpus = {
        sample: label for label, samples in BUILTIN_SAMPLES.items() for sample in samples
    }
    for sample in extra_samples:
        text = str(sample.get("样本原文") or "").strip()
        label = str(sample.get("标注结论") or "").strip()
        if text and label:
            corpus[text] = label
    return corpus


def classify(text: str, corpus: dict[str, str]):
    """返回（标签或 None、最高分、最相近样本）。标签为 None 表示应当转人工。"""
    examples = [(label, sample) for sample, label in corpus.items()]
    if not examples:
        return None, 0.0, None
    documents = [tokens(sample) for _, sample in examples]
    frequency = Counter(term for doc in documents for term in doc)
    total = len(documents)

    def vector(counts):
        return {
            term: (1 + log(count)) * (1 + log((1 + total) / (1 + frequency[term])))
            for term, count in counts.items()
        }

    query = vector(tokens(text))
    query_norm = sqrt(sum(value * value for value in query.values()))
    scores: dict[str, tuple[float, str]] = {}
    for (label, sample), doc in zip(examples, documents):
        vec = vector(doc)
        denom = query_norm * sqrt(sum(value * value for value in vec.values()))
        similarity = (
            sum(value * vec.get(term, 0) for term, value in query.items()) / denom
            if denom
            else 0.0
        )
        if label not in scores or similarity > scores[label][0]:
            scores[label] = (similarity, sample)
    ranked = sorted(scores, key=lambda label: scores[label][0], reverse=True)
    best = ranked[0]
    score, sample = scores[best]
    runner_up = scores[ranked[1]][0] if len(ranked) > 1 else 0.0
    certain = score >= MIN_SCORE and score - runner_up >= MIN_MARGIN
    return (best if certain else None, round(score, 4), sample if score else None)


def neighbours(text: str, corpus: dict[str, str], limit: int = 3):
    """按相似度从高到低给出最相近的样本，供界面展示引用依据。"""
    examples = [(label, sample) for sample, label in corpus.items()]
    documents = [tokens(sample) for _, sample in examples]
    frequency = Counter(term for doc in documents for term in doc)
    total = len(documents)

    def vector(counts):
        return {
            term: (1 + log(count)) * (1 + log((1 + total) / (1 + frequency[term])))
            for term, count in counts.items()
        }

    query = vector(tokens(text))
    query_norm = sqrt(sum(value * value for value in query.values()))
    ranked = []
    for (label, sample), doc in zip(examples, documents):
        vec = vector(doc)
        denom = query_norm * sqrt(sum(value * value for value in vec.values()))
        similarity = (
            sum(value * vec.get(term, 0) for term, value in query.items()) / denom
            if denom
            else 0.0
        )
        ranked.append((round(similarity, 4), label, sample))
    ranked.sort(key=lambda item: (-item[0], item[2]))
    return [
        {"score": score, "label": label, "sample": sample}
        for score, label, sample in ranked[:limit]
        if score > 0
    ]


def suggest(text: str, extra_samples=()) -> dict:
    """给出一条条款原文的建议类型、相近样本和是否需要人工复核。"""
    corpus = build_corpus(extra_samples)
    label, score, sample = classify(text, corpus)
    return {
        "suggested": label,
        "score": score,
        "example": sample,
        "needs_review": label is None,
        "neighbours": neighbours(text, corpus),
        "corpus_size": len(corpus),
    }
