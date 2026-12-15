"""The answer prompt. Shared word for word by every system, so only retrieval differs."""
from __future__ import annotations

import re

ANSWER_SYSTEM = """You are a careful news analyst. Answer the question using only the context.
Every context item names its news source and publication date; questions often refer to
articles by source and date, so use them.

Rules:
- The final answer is as short as possible: a name, "Yes", "No", or one short phrase.
- If the context does not hold enough information to answer, the answer is "Insufficient information."
- Think step by step in at most five short lines, then end with exactly one line:
Answer: <final answer>"""

ANSWER_USER = """Context:
{context}

Question: {question}"""

PROMPT_VERSION = "answer-v1"

_ANSWER_LINE = re.compile(r"^\s*answer\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)


def extract_answer(text: str) -> str:
    """The text after the last `Answer:` line; the whole reply if there is none."""
    found = _ANSWER_LINE.findall(text)
    answer = found[-1] if found else text.strip()
    return answer.strip().strip('"').strip()
