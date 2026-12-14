# Wirepath walkthrough: script

About 6 to 7 minutes. Face cam in a corner, screen for the rest.
Lines are short so you can glance and speak. Say them in your own words; your voice only.

## Before you record

- API running with the real key, and the demo desk ingested (`make ingest`).
- Make a desk before recording and add 5 to 8 articles to it, so nothing waits on camera.
  Keep one RSS feed to add live.
- Ask every question below once. Keep the ones that answer well, swap the rest.
  Check the "as of" pair in section 4 especially.
- Browser zoom 125%, other tabs closed, notifications off.
- Loom or OBS, 1080p, face cam on.

---

## 1. Intro (0:00 to 0:30)

**Screen:** your face, then the landing page.

> Hi, I'm Saurav. This is Wirepath.
>
> If you follow the news for work, the hard questions aren't "what did this article say".
> They're "how is this person connected to that company", and "what changed since last week".
>
> Search and vector RAG find paragraphs that look like your question.
> They don't know how things connect, or when they happened.
>
> Wirepath puts the news into a graph, so it can answer those questions.

## 2. Make a desk, add news (0:30 to 1:30)

**Screen:** type "AI desk", click **Create desk**. In **Sources**, pick **RSS feed**, paste
`https://techcrunch.com/feed/`, click **Add to the graph**.

> A desk is your own graph. No sign-up. The link is the key.
>
> I'll add TechCrunch's RSS feed.
> Wirepath reads each article. SelfGraph pulls out the people, companies and facts,
> and stores them in HydraDB, with the date each one was reported.
>
> You can watch each article go from queued, to processing, to done.
> A single link, or pasted text, works the same way.

**Screen:** open the demo desk (header: **demo desk**).

> For the rest of the demo I'll use the demo desk:
> 609 real news articles, from September to December 2023.

## 3. Ask (1:30 to 2:45)

**Screen:** ask *What happened between OpenAI's board and Sam Altman in November 2023?*
Click a citation number. Point at the graph. Click a name in the graph.

> Here's a question.
>
> The answer is short, and every claim has a number.
> Click a number and you see the exact passage, the outlet and the date.
>
> This is the path: the people, companies and articles the answer actually used.
> Solid arrows are facts. Dashed lines mean an article mentions that name.
>
> Click any name and you're on its page.

## 4. Ask as of a date (2:45 to 3:20)

**Screen:** set **as of** to 18 Nov 2023, ask *Who is running OpenAI?*
Then change **as of** to 1 Dec 2023 and ask again.

> Every fact keeps the date it was reported.
> So I can ask the same question as of November 18th...
> and again as of December 1st.
>
> The answer changes, because the news changed.
> Plain vector search can't do this. It doesn't know when something was true.

## 5. Entity page (3:20 to 4:10)

**Screen:** open Sam Bankman-Fried. Set **What changed since** to 25 Oct 2023.
Scroll the facts. Point at the coverage timeline on the right.

> This is Sam Bankman-Fried's page.
>
> At the top: what changed since a date I pick.
> Here, everything reported after October 25th.
> Each fact shows the article and the quote it came from.
>
> On the right, every article that mentions him, oldest first.
>
> For a PR team or an analyst, this is the Monday morning view:
> what's new about the people I track.

## 6. Connect (4:10 to 4:45)

**Screen:** **connect** in the header. Pick Sam Altman and Microsoft.

> How are Sam Altman and Microsoft connected?
>
> Wirepath finds the shortest chain of reported facts between them.
> Every step has its source, so you can check it instead of trusting it.

## 7. Share (4:45 to 5:00)

**Screen:** back to an answer, click **share answer**, open the link in a new tab.

> Every answer has its own link, with its sources and its graph.
> You send it to a client or your team, and they see the evidence, not just a claim.

## 8. How it's built (5:00 to 5:40)

**Screen:** the "How it works" part of the README.

> Under the hood:
> SelfGraph turns text into entities and facts, using Claude Haiku.
> HydraDB stores the graph. Each desk is its own namespace.
>
> To answer, SelfGraph walks the graph from the question and collects passages and facts.
> Haiku writes the answer from only that context.
>
> The API is FastAPI, the site is Next.js,
> and it all deploys on one server with one command.

## 9. Benchmark (5:40 to 6:20)

**Screen:** the **benchmark** page, or `results/report-test.md`.
Fill in the numbers only after the real test run. If it hasn't run, cut this section.

> We also tested it against vector RAG on MultiHop-RAG.
> 609 articles, and 2,300 test questions we ran only once, with settings frozen first.
>
> Same text, same chunks, same prompt, same model. Only the retrieval is different.
>
> Graph: [X]%. RAG: [Y]%.
> Cost per question: [A] against [B].
>
> `make eval` reruns every number.

## 10. What we found upstream (6:20 to 6:50)

**Screen:** PR #1499 on GitHub, then `infra/repro_hydradb_kill.sh` and its output.

> Building this, we hit real problems, and fixed what we could.
>
> SelfGraph's CI never ran its tests on HydraDB, and 10 tests failed there.
> We fixed them and added HydraDB to CI. That's PR 1499.
>
> In HydraDB: after a crash, the node says it's ready, but it can't write anymore.
> We wrote a three-step repro, and built the deploy around it.
>
> Everything is open source, MIT. Thanks for watching.
