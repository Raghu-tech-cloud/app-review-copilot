# App Review Copilot

**Type any Play Store app. The site collects its recent reviews, reads a fair sample with AI, and shows what users complain about, how it changes month by month, and what to fix first. Compare up to 4 apps to see which one users complain about least.**

- **Live app:** _add your Streamlit link_
- **Demo video (2 min):** _add Loom link_
- **Author:** Dharavathu Raghu, B.Tech Biological Engineering, IIT Madras
- Independent portfolio project, not affiliated with any app.

---

## 1. Two users, one tool

| User | Question | What the tool shows |
|---|---|---|
| **Product manager** of an app | "What should we fix first?" | Ranked problems, month-by-month trend, real quotes, top 3 fixes |
| **Customer** choosing an app (e.g. a student buying medicines) | "Which app should I use?" | Apps ranked by complaints about the problems *they* care about |

Reading thousands of reviews by hand is slow: I tagged 31 Tata 1mg reviews by hand and it took hours. Tata 1mg alone gets about 2,000 Play Store reviews a month.

---

## 2. How it works

```mermaid
flowchart LR
    A[App name] --> B[Find app on<br/>Play Store]
    B --> C[Collect all reviews<br/>from last N months]
    C --> D[Fair sample<br/>per month]
    D --> E[AI finds themes,<br/>then tags reviews]
    E --> F[Code counts, weights,<br/>checks quotes]
    F --> G[Results + fixes<br/>or app ranking]
```

1. **Collect:** the site finds the app by name and downloads every Google Play review (India, English) from the chosen months. No user names are saved. Results are cached for 6 hours.
2. **Sample fairly:** reviews are grouped by month. From each month the AI reads up to N random reviews (default 80).
   - Complaints are rare but explain problems, so by default up to 60% of each month's sample is 1★–2★ reviews.
   - **Each review read is weighted** by how many reviews it stands for. Example, Tata 1mg, Nov 2026: 1,393 five-star reviews, 26 read, so each counts for ~54; 178 one-star reviews, 44 read, so each counts for ~4. All percentages use these weights, so they match the real month.
   - The site shows a table: for each month and star, how many reviews existed and how many were read.
3. **Find themes:** the AI reads 100 random reviews and proposes 8–14 themes for that app (or shared themes when comparing apps).
4. **Tag:** the AI tags each sampled review (several themes allowed), flags users who say they will leave, and copies one short quote.
5. **Check:** code (not the AI) counts and weights everything. Each quote must appear word for word in its review, or it is flagged.
6. **Recommend / rank:** for one app, the AI suggests 3 fixes using only the computed numbers, and cited review IDs are checked. For several apps, code ranks them by the share of complaints about the problems the user picked.

---

## 3. Is the AI correct? (eval)

I hand-tagged 31 Tata 1mg reviews ([`data/golden_set.csv`](data/golden_set.csv)) and compared the AI's tags against them:

| Metric | Result |
|---|---|
| Precision (AI's tags that were right) | 89% |
| Recall (right tags the AI found) | 96% |
| Reviews fully correct | 21 of 31 |
| "Will leave" flag correct | 28 of 31 |

The AI rarely missed a problem; its main error was adding an extra tag. The test set is small, so the next step is 100–200 hand-tagged reviews (including Hindi/Hinglish) and a weekly spot check of 30 random tagged reviews.

---

## 4. First real data: Tata 1mg (Play Store)

| Month | Reviews | 1★ | 1★ share |
|---|---|---|---|
| Sep 2026 (from 13th) | 1,636 | 156 | 9.5% |
| Oct 2026 | 2,514 | 235 | 9.3% |
| Nov 2026 | 1,913 | 178 | 9.3% |
| Dec 2026 (to 12th) | 431 | 71 | 16.5% |

73% of reviews are 5★ and very short (7 words on average), which is why the complaint-focused sample is the default. The 1★ share nearly doubled in early December, which is exactly the kind of change the month-by-month view is built to catch.

**AI findings:** _fill after running the live app_

---

## 5. Failure modes and guardrails

| Risk | Example | How it is handled |
|---|---|---|
| Mixed reviews | 5★ but "app lags at payment" | AI told to judge the text, not the stars |
| Made-up numbers | AI says "70%" | All numbers computed by code |
| Made-up quotes | AI rewrites a quote | Quote must match the review text, else flagged |
| Fake evidence | AI cites a review that does not exist | Unknown review IDs removed |
| Biased sample | Hand-picked or only angry reviews | Random sample per month, weighted back |
| Hinglish / sarcasm | "Marna ho toh use this app" | Shown in the full table for human check |
| Reviews ≠ facts | Complaints, not delivery logs | Ranking labelled "based on what users report" |
| Free AI limit | Too many calls | Batches of 40 reviews, results cached 6 hours |

---

## 6. Success metrics

| Metric | Target |
|---|---|
| Time from app name to results | Under 3 minutes for 3 months of reviews |
| Tagging precision / recall on golden set | Above 85% |
| Testers who say the output would change a decision | 3 of 5 |

## 7. Real user feedback

| Tester (role) | What helped | What confused them | What I changed |
|---|---|---|---|
| _1_ | | | |
| _2_ | | | |
| _3_ | | | |

---

## 8. Run it yourself

```
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # add your Gemini API key
streamlit run streamlit_app.py
```

## 9. Next steps

- App Store reviews as a second source.
- Hindi and Hinglish support in the golden set.
- Email alert when a complaint theme rises by more than 5 points in a month.
