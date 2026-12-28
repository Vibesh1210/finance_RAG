"""Token counts. A token is the unit a model reads, roughly three-quarters of a word.

`count_tokens` is exact (bge-m3's own tokenizer) and is used when chunks are cut.
`estimate_tokens` needs no library or download and is used when answering, for text without
a stored count. Our filings average 4.17 characters per token (measured over all 7,037
chunks); dividing by 3.5 overestimates on purpose, so a budget is not overrun.
"""

from __future__ import annotations

import math
from functools import lru_cache


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / 3.5))


@lru_cache(maxsize=1)
def _tokenizer(model: str):
    from huggingface_hub import hf_hub_download  # 'embed' dependency group
    from tokenizers import Tokenizer

    return Tokenizer.from_file(hf_hub_download(model, "tokenizer.json"))


def count_tokens(text: str, *, model: str = "BAAI/bge-m3") -> int:
    """Exact count without the two markers the model adds around every text."""
    return len(_tokenizer(model).encode(text, add_special_tokens=False).ids)
