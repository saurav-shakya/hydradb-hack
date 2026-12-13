# Wirepath go-to-market

## One line

Wirepath answers questions about who did what, with whom, and when across a news archive,
and shows the path and the sources so the answer can be checked and shared.

## Who buys first

We start with people who are paid to be right about connections and timing, and who
already read a lot of news to get there.

| Segment | The job | Why today's tools fall short |
|---|---|---|
| PR and comms teams | "Who covered our launch, and did the story change after the recall?" | Media monitoring counts mentions and scores sentiment. It does not answer how two stories relate or what changed between them. |
| Analysts (buy-side, VC) | "Which outlets linked this founder to that fund, and since when?" | Search returns 50 articles. A chatbot answers but cites the wrong one, or none. |
| Due diligence and corporate intel | "What was known about this company on the day we signed?" | Few tools answer "as of a date", and that is the question an audit asks. |
| Newsroom researchers | "Have we or others reported this link before?" | Archive search finds words, not relationships. |

**First target: PR and comms agencies.** They have a weekly reporting rhythm, a budget
line for monitoring already, and a client who asks "so what changed?" every week.

## The wedge

Three things a vector RAG answer cannot give, and the benchmark tests each one:

1. **The path.** Every answer shows the entities and relations it used, with numbered
   citations to the passages. A user checks the answer in seconds instead of rereading.
2. **Time.** Every fact carries the date it was published. "As of" answers from what was
   known on a given day, and comparison and temporal questions use the dates directly.
3. **A link you can share.** An answer with its path and sources is a small report.
   That turns users into distributors: every shared answer is a demo.

## Proof

The hackathon benchmark is our sales asset: the same model, the same text, a public
dataset with gold answers, and a number anyone can rerun with `make eval`. The headline
table and per-type results are in the [README](../README.md). We lead with the question
types where the graph helps most (comparison and temporal) and say plainly where it does not.

## Pricing (to test)

| Plan | Price | For |
|---|---|---|
| Free | $0 | public news archive, 20 questions a day, shareable answers |
| Pro | $49 per seat a month | your own feeds and uploads, alerts when a fact about a tracked entity changes |
| Team | $299 a month | a shared graph for the team, API access, SSO later |

Unit economics come from our own logs, not guesses: the benchmark records the LLM cost of
every question and the one-time cost to build the graph. Once the test run is in, we set
the Free quota so it costs us under $0.10 per user a day, and check that a Pro seat at 40
questions a working day stays above 80% gross margin. The numbers go in this section after
`make eval`.

## Channels

1. **Build in public on X and LinkedIn.** The launch video shows a real question, the
   path, and the benchmark table. One post per finding ("graph vs RAG on temporal
   questions"), each with the rerun command.
2. **The open-source repo.** Developers who want graph RAG on their own documents clone
   the harness. That is our top of funnel for the Team plan and the API.
3. **Comms agencies, direct.** 20 agencies, a personal demo on their own client's news
   from the last month, and a 2-week free Pro trial. Goal: 3 paying teams.
4. **Communities**: the HydraDB and SelfGraph Discord, r/LocalLLaMA and r/MachineLearning
   for the benchmark write-up, and PR and comms Slack groups for the product.

## First 30 days after the hackathon

| Week | Goal | Measure |
|---|---|---|
| 1 | Launch post, video, and benchmark write-up | 1,000 site visits, 100 questions asked |
| 2 | Own-feed upload (RSS) behind Pro | 10 Pro trials |
| 3 | 20 agency demos | 5 active trial teams |
| 4 | First invoices | 3 paying teams, answer-share rate above 20% |

The metric we watch most: **share rate**, the share of answers that get shared. It tells
us whether the path and sources are worth showing to someone else.

## Risks

- **Coverage.** A graph is only as good as its feeds. We start with a fixed archive and
  add feeds one customer at a time.
- **Extraction cost.** Building the graph costs LLM calls per article. The benchmark
  reports this cost, and the response cache means each article is paid for once.
- **Licensing.** News content has terms of use. Paid plans run on feeds the customer is
  licensed to read; the public demo uses an open-licensed dataset.
