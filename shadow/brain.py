"""The 'brain': a tiny, dependency-free text classifier plus risk rules.

It is deliberately small and explainable. Swap it for an LLM or anything else by
passing a different class with the same three methods (fit / predict / top_words)
to Engine(brain_cls=...).
"""
import math
import re
from collections import Counter

STOP = set("""a an the and or but if of to in on for with at by from is are was were be been am i me my we our you
your it its this that these those as so do does did have has had can could would should will please hi hello dear
thanks thank regards team there then than just also very really get got""".split())

_WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")


def _stem(w):
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("ing") and len(w) > 5:
        w = w[:-3]
    elif w.endswith("ed") and len(w) > 4:
        w = w[:-2]
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        w = w[:-1]
    if w.endswith("e") and len(w) > 4:
        w = w[:-1]
    return w


def tokenize(text):
    return [_stem(w) for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in STOP]


RISK = {
    "legal": re.compile(r"\b(lawyer|attorney|legal action|lawsuit|sue you|chargeback|police|consumer court)\b", re.I),
    "angry": re.compile(r"(!{3,})|\b(unacceptable|furious|outraged|speak to a manager)\b", re.I),
}


def risk_flags(text):
    return [name for name, rx in RISK.items() if rx.search(text)]


class NaiveBayes:
    ALPHA = 0.5

    def __init__(self, labels):
        self.labels = list(labels)
        self.n = 0
        self.prior = Counter()
        self.counts = {l: Counter() for l in self.labels}
        self.totals = Counter()
        self.vocab = set()

    def fit(self, examples):
        for text, label in examples:
            if label not in self.counts:
                continue
            self.n += 1
            self.prior[label] += 1
            for tok, c in Counter(tokenize(text)).items():
                c = min(c, 2)
                self.counts[label][tok] += c
                self.totals[label] += c
                self.vocab.add(tok)
        return self

    def _ll(self, label, tok):
        v = max(len(self.vocab), 1)
        return math.log((self.counts[label][tok] + self.ALPHA) / (self.totals[label] + self.ALPHA * v))

    def predict(self, text):
        L = len(self.labels)
        toks = tokenize(text)
        known = [t for t in toks if t in self.vocab]
        if not known or self.n == 0:
            return {"label": self.labels[0], "confidence": 1.0 / L, "probs": {l: 1.0 / L for l in self.labels},
                    "evidence": [], "known_ratio": 0.0}
        T = len(known)
        scale = 1.0 / math.sqrt(T)  # soften: naive Bayes is wildly over-confident on long texts
        scores = {}
        for l in self.labels:
            prior = math.log((self.prior[l] + 1) / (self.n + L))
            scores[l] = prior + scale * sum(min(c, 2) * self._ll(l, t) for t, c in Counter(known).items())
        m = max(scores.values())
        exps = {l: math.exp(s - m) for l, s in scores.items()}
        z = sum(exps.values())
        probs = {l: e / z for l, e in exps.items()}
        label = max(probs, key=probs.get)
        conf = probs[label]
        # Not enough training data yet -> pull toward "I don't know".
        sufficiency = min(1.0, self.n / (3.0 * L))
        conf = conf * sufficiency + (1 - sufficiency) / L
        known_ratio = len(known) / max(len(toks), 1)
        if known_ratio < 0.4:
            conf = min(conf, 0.5)  # wording I mostly haven't seen before
        others = [l for l in self.labels if l != label]
        ev = sorted(set(known), key=lambda t: self._ll(label, t) - sum(self._ll(o, t) for o in others) / len(others),
                    reverse=True)[:4]
        return {"label": label, "confidence": conf, "probs": probs, "evidence": ev, "known_ratio": known_ratio}

    def top_words(self, label, k=6):
        others = [l for l in self.labels if l != label]
        rows = []
        for tok, c in self.counts[label].items():
            if c < 2:
                continue
            diff = self._ll(label, tok) - sum(self._ll(o, tok) for o in others) / len(others)
            rows.append((diff, tok))
        rows.sort(reverse=True)
        return [t for _, t in rows[:k]]
