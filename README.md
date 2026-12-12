# App Review Copilot

**Type any Play Store app name. The website collects its recent reviews, reads a fair sample with AI, and shows what users complain about, how it changes month by month, and what to fix first. It can also compare up to 4 apps.**

- **Live website:** https://app-review-copilot.streamlit.app
- **Author:** Dharavathu Raghu, B.Tech Biological Engineering, IIT Madras

---

## 1. Who it is for

| User | Question | What the website shows |
|---|---|---|
| **Product manager** of an app | "What should we fix first?" | Ranked problems, month-by-month trend, real quotes, top 3 fixes |
| **Customer** choosing an app | "Which app should I use?" | Apps ranked by complaints about the problems they care about |

---

## 2. How it works

```mermaid
flowchart TD
    A[App name] --> B[Find app on<br/>Play Store]
    B --> C[Collect all reviews<br/>from last N months]
    C --> D[Fair sample<br/>per month]
    D --> E[AI finds themes,<br/>then tags reviews]
    E --> F[Code counts, weights,<br/>checks quotes]
    F --> G[Results + fixes<br/>or app ranking]
```

1. **Collect:** finds the app by name and downloads every Google Play review (India, English) from the chosen months. No user names are saved.
2. **Sample fairly:** reviews are grouped by month (or by week for very popular apps, where the data covers only a few weeks). From each period, the AI reads up to N random reviews (default 120). By default, up to 60% of each month's sample is 1★–2★ reviews, because complaints explain the problems.
3. **Weight back:** each review read counts for the number of reviews it stands for. So all percentages match the real month. The website shows, for every month and star, how many reviews existed and how many were read.
4. **Find themes:** the AI reads 100 random reviews and proposes 8–14 themes for that app (shared themes when comparing apps).
5. **Tag:** the AI tags each sampled review, marks users who say they will leave, and copies one short quote.
6. **Check:** code (not the AI) counts everything. Each quote must appear word for word in its review, or it is flagged.
7. **Results:** for one app, the AI suggests 3 fixes from the computed numbers. For several apps, code ranks them by complaints about the problems the user picked.

---

## 3. Guardrails

| Risk | How it is handled |
|---|---|
| AI makes up numbers | All numbers are computed by code |
| AI makes up quotes | Quote must match the review text, else flagged |
| AI cites a review that does not exist | Unknown review IDs are removed |
| Unfair sample | Random sample per month, weighted back |
| Reviews are opinions, not facts | Ranking is labelled "based on what users report" |
| Small numbers look like trends | Every % shows how many reviews it is based on; below 5 it is marked, and the AI may not call it a trend |
| Very popular apps | At most 15,000 reviews per app; the site warns when this covers less than the chosen months |
| Free AI limit | Reviews sent in batches of 40; results cached for 6 hours |

---

## 4. Results (real run, December 2026)

### One app: Tata 1mg

6,522 Play Store reviews from 13 Sep to 11 Dec 2026. The AI read a fair sample of 400.

![Top fixes](screenshots/2-top-fixes.png)

**What unhappy (1–2★) users complain about:**

| Problem | Share of unhappy users |
|---|---|
| Late delivery | 29% |
| Poor customer support | 26% |
| Unexpected order cancellations | 14% |
| Payment and refund issues | 12% |
| Unreliable delivery partners | 6% |
| Limited medicine availability | 5% |

![Problems](screenshots/3-problems.png)

**Trend:** in early December, support complaints rose to 7% of all reviews (from 3–4% in Sep–Nov) and late delivery to 6% (from 3%). Both are based on 14+ reviews in each month, so they are real changes, not chance.

![Month by month](screenshots/4-month-by-month.png)

The website shows exactly which reviews were read:

![Reviews used](screenshots/1-reviews-used.png)

### Comparing apps: Tata 1mg vs PharmEasy vs Netmeds

Problems picked: late delivery, refund issues, poor customer support.

| App | Complaints per 100 reviews | Play Store rating |
|---|---|---|
| Tata 1mg | 7 | 4.6 |
| PharmEasy | 26 | 4.5 |
| Netmeds | 28 | 4.4 |

The star ratings are almost the same (4.4–4.6), but the complaints differ by about 4 times. Reviews show what star ratings hide.

![Compare ranking](screenshots/5-compare-ranking.png)
![Compare problems](screenshots/6-compare-problems.png)

## 5. User feedback

| Tester (role) | What helped | What confused them | What I changed |
|---|---|---|---|
| _1_ | | | |
| _2_ | | | |
| _3_ | | | |

---

## 6. Run it yourself

```
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # add your Gemini API key
streamlit run streamlit_app.py
```
