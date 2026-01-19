from typing import List

_TRANSFORMERS_AVAILABLE = False
_hf_pipeline = None

try:
    # Optional DL inference if transformers is installed locally
    from transformers import pipeline  # type: ignore
    _hf_pipeline = pipeline("sentiment-analysis")
    _TRANSFORMERS_AVAILABLE = True
except Exception:
    _TRANSFORMERS_AVAILABLE = False

# Lightweight ML fallback (no network): TF-IDF + LogisticRegression
_ml_clf = None
_ml_vec = None
try:
    from sklearn.feature_extraction.text import TfidfVectorizer  # type: ignore
    from sklearn.linear_model import LogisticRegression  # type: ignore
    from sklearn.pipeline import make_pipeline  # type: ignore
    # Tiny seed dataset focused on Indian street-food complaints
    _texts: List[str] = [
        "great taste fresh dosa chutney loved it",  # 1
        "clean stall polite vendor good service",    # 1
        "food was cold and stale dosa rubbery",     # 2
        "overpriced and slow service long wait",    # 2
        "dirty plates found hair in chaat",         # 3
        "spoiled food got food poisoning vomiting", # 3
        "filthy cart insects around unhygienic",    # 3,
        "average tea okay nothing special",         # 1,
        "rude behaviour late delivery",             # 2,
        "rotten smell biryani contaminated",        # 3,
    ]
    _labels: List[int] = [1,1,2,2,3,3,3,1,2,3]
    _ml_clf = make_pipeline(TfidfVectorizer(ngram_range=(1,2), min_df=1), LogisticRegression(max_iter=200))
    _ml_clf.fit(_texts, _labels)
except Exception:
    _ml_clf = None
    _ml_vec = None

def _dl_analyze(text: str) -> int:
    res = _hf_pipeline(text)[0]
    label = res.get("label", "")
    score = float(res.get("score", 0.0))
    if label.upper().startswith("NEG"):
        if score >= 0.9:
            return 3
        if score >= 0.5:
            return 2
        return 2
    return 1

def _ml_analyze(text: str) -> int:
    pred = _ml_clf.predict([text])[0]
    try:
        return int(pred)
    except Exception:
        return 2 if pred else 1

def _heuristic(text: str) -> int:
    lowered = (text or "").lower()
    high = ["food poisoning","spoiled","rotten","vomit","bleeding","contaminated","filthy","maggot"]
    if any(k in lowered for k in high):
        return 3
    medium = ["bad","rude","dirty","stale","cold","overpriced","smelly","hair","insect","late","slow"]
    hits = sum(1 for w in medium if w in lowered)
    return 2 if hits >= 2 else 1

def analyze(text: str) -> int:
    """
    Returns severity 1 (low), 2 (medium), 3 (high) based on complaint text.
    Priority:
      1) DL (Transformers) if available locally
      2) ML TF-IDF + LogisticRegression fallback
      3) Heuristic keywords as last resort
    """
    try:
        if _TRANSFORMERS_AVAILABLE and _hf_pipeline is not None:
            return _dl_analyze(text)
        if _ml_clf is not None:
            return _ml_analyze(text)
        return _heuristic(text)
    except Exception:
        return _heuristic(text)
