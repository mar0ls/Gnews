"""Local models: headline translation (Hy-MT3) and sentiment, kept in the project folder."""

from functools import lru_cache
from importlib.util import find_spec

import runtime

SENTIMENT_MODEL = "lxyuan/distilbert-base-multilingual-cased-sentiments-student"  # Apache 2.0
SENTIMENT_REVISION = "cf991100d706c13c0a080c097134c05b7f436c45"
BATCH = 16


def available():
    return all(find_spec(name) for name in ("torch", "transformers"))


def translate_batch(texts, source, target):
    """Translate headlines; the model detects the source language by itself."""
    if source == target:
        return list(texts)
    return [runtime.translate(text, target) for text in texts]


@lru_cache(maxsize=1)
def _classifier():
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline

    options = {"revision": SENTIMENT_REVISION, "cache_dir": runtime.DATA_DIR / "hf"}
    return pipeline(
        "text-classification",
        model=AutoModelForSequenceClassification.from_pretrained(SENTIMENT_MODEL, **options),
        tokenizer=AutoTokenizer.from_pretrained(SENTIMENT_MODEL, **options),
        top_k=None,
    )


def sentiment_batch(texts):
    """(label, score) per text; score = P(positive) - P(negative), from -1 to 1."""
    results = []
    for start in range(0, len(texts), BATCH):
        for scores in _classifier()(texts[start : start + BATCH], truncation=True):
            by_label = {item["label"]: item["score"] for item in scores}
            label = max(by_label, key=by_label.get)
            results.append((label, round(by_label["positive"] - by_label["negative"], 3)))
    return results


def download_all():
    """Fetch everything now, so the first analysis does not have to."""
    runtime.ensure()
    _classifier()
