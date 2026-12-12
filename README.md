# App Review Copilot

**Type any Play Store app name. The website collects its recent reviews, reads a fair sample with AI, and shows what users complain about, how it changes month by month, and what to fix first. It can also compare up to 4 apps.**

- **Live website:** _add your Streamlit link_
- **Demo video (2 min):** _add Loom link_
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
flowchart LR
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

## 4. Results

_Fill after running the live website: main findings for the apps you analysed._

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
