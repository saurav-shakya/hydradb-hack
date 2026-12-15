# Dev log

Dev split only (256 questions). Nothing here touches the test split.

## 2026-12-13 13:20 IST: RAG retrieval recall on dev

Evidence recall = share of a question's gold evidence articles that appear in the
retrieved chunks (null queries excluded, 226 questions). bge-base-en-v1.5, exact
cosine search, 512-token chunks with a source/date/title header.

| k chunks | 4 | 6 | 8 | 10 |
|---|---|---|---|---|
| evidence recall | 48.0% | 55.5% | 60.6% | 66.7% |

Takeaway: questions need 2 to 4 articles, and top-k similarity keeps finding several
chunks of the same article instead of the second article. The graph system should
reach the other article through a shared entity. The RAG `k` used in the final table
will be picked by dev **accuracy**, from {4, 6, 8, 10}.
