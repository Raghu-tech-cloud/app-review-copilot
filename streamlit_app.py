"""
App Review Copilot
Type any Play Store app name. The site collects its recent reviews, an AI tags them,
and you get ranked problems, month-by-month trends, verified quotes and fixes.
Compare up to 4 apps to see which one users complain about least.
"""
import datetime as dt
import json
import random
import re

import altair as alt
import pandas as pd
import streamlit as st
from google_play_scraper import Sort, reviews, search

st.set_page_config(page_title="App Review Copilot", page_icon="📊", layout="wide")

BATCH = 40          # reviews per AI call
MAX_PER_APP = 15000  # safety limit on collected reviews per app
MAX_SAMPLE = 400     # max reviews sent to the AI per app


# ---------------------------------------------------------------- AI helper
def secret(name, default=None):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


class AIError(Exception):
    pass


def ask_ai(prompt: str):
    """Send a prompt, get parsed JSON back. Uses Gemini or Claude, whichever key is set."""
    gkey, akey = secret("GEMINI_API_KEY"), secret("ANTHROPIC_API_KEY")
    try:
        if gkey:
            from google import genai
            client = genai.Client(api_key=gkey)
            models = [secret("GEMINI_MODEL")] + ["gemini-flash-lite-latest", "gemini-flash-latest",
                                                 "gemini-3.1-flash-lite", "gemini-3-flash"]
            text, last = None, None
            for model in [m for m in models if m]:
                try:
                    r = client.models.generate_content(
                        model=model, contents=prompt,
                        config={"response_mime_type": "application/json", "temperature": 0})
                    text = r.text
                    break
                except Exception as e:  # model name not available: try the next one
                    last = e
                    if "404" not in str(e) and "NOT_FOUND" not in str(e):
                        raise
            if text is None:
                raise last
        elif akey:
            import anthropic
            client = anthropic.Anthropic(api_key=akey)
            r = client.messages.create(
                model=secret("CLAUDE_MODEL", "claude-haiku-5-5"), max_tokens=8000,
                messages=[{"role": "user", "content": prompt}],
            )
            text = r.content[0].text
        else:
            raise AIError("No AI key found. Add GEMINI_API_KEY (or ANTHROPIC_API_KEY) in the app's secrets.")
    except AIError:
        raise
    except Exception as e:
        msg = str(e)
        if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "rate" in msg.lower():
            raise AIError("The AI's free limit is used up for now. Try again in a few minutes, or use fewer reviews per month.")
        raise AIError(f"The AI call failed: {msg[:200]}")
    m = re.search(r"[\[{].*[\]}]", text, re.S)
    if not m:
        raise AIError("The AI did not return valid data. Please try again.")
    return json.loads(m.group(0))


# ---------------------------------------------------------------- data collection
@st.cache_data(ttl=6 * 3600, show_spinner=False)
def find_app(name: str):
    if re.fullmatch(r"[a-zA-Z0-9_]+(\.[a-zA-Z0-9_]+)+", name.strip()):
        from google_play_scraper import app as app_info
        a = app_info(name.strip(), lang="en", country="in")
        return {"id": a["appId"], "title": a["title"], "icon": a.get("icon"), "score": a.get("score")}
    res = search(name, lang="en", country="in", n_hits=3)
    if not res:
        return None
    a = res[0]
    return {"id": a["appId"], "title": a["title"], "icon": a.get("icon"), "score": a.get("score")}


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def collect(app_id: str, months: int):
    since = dt.date.today() - dt.timedelta(days=30 * months)
    out, token = [], None
    while len(out) < MAX_PER_APP:
        batch, token = reviews(app_id, lang="en", country="in", sort=Sort.NEWEST,
                               count=200, continuation_token=token)
        if not batch:
            break
        keep = [r for r in batch if r["at"].date() >= since]
        out.extend(keep)
        if len(keep) < len(batch) or token is None:
            break
    rows = []
    for i, r in enumerate(out, 1):
        text = " ".join((r.get("content") or "").split())
        if text:
            rows.append({"id": f"{i:05d}", "date": r["at"].date().isoformat(),
                         "month": r["at"].strftime("%Y-%m"), "stars": int(r["score"]), "text": text})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- fair sampling
def allocate(groups: dict, n: int):
    """Split n across groups in proportion to their size (largest remainder)."""
    total = sum(len(v) for v in groups.values())
    if total == 0 or n <= 0:
        return {k: 0 for k in groups}
    exact = {k: min(len(v), n * len(v) / total) for k, v in groups.items()}
    alloc = {k: int(e) for k, e in exact.items()}
    for k in sorted(exact, key=lambda k: exact[k] - alloc[k], reverse=True):
        if sum(alloc.values()) >= n:
            break
        if alloc[k] < len(groups[k]):
            alloc[k] += 1
    return alloc


def sample_month(df: pd.DataFrame, n: int, focus: bool, rng: random.Random):
    """Random sample of one month. Each review gets a weight = how many reviews it stands for."""
    groups = {s: g for s, g in df.groupby("stars")}
    if len(df) <= n:
        alloc = {s: len(g) for s, g in groups.items()}
    elif focus:
        low = {s: g for s, g in groups.items() if s <= 2}
        high = {s: g for s, g in groups.items() if s > 2}
        q = min(sum(len(g) for g in low.values()), round(n * 0.6))
        alloc = {**allocate(low, q), **allocate(high, n - q)}
    else:
        alloc = allocate(groups, n)
    parts = []
    for s, g in groups.items():
        k = alloc.get(s, 0)
        if k:
            take = g.sample(n=k, random_state=rng.randint(0, 10**6)).copy()
            take["weight"] = len(g) / k
            parts.append(take)
    return pd.concat(parts) if parts else df.iloc[0:0].assign(weight=[])


def add_period(df):
    """Group by month, or by week when the data covers less than ~2 months.
    Each period is labelled with its real dates, so part-periods are visible."""
    d = pd.to_datetime(df["date"])
    unit = "week" if (d.max() - d.min()).days < 60 else "month"
    key = (d - pd.to_timedelta(d.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d") if unit == "week" \
        else d.dt.strftime("%Y-%m")
    rng_ = d.groupby(key).agg(["min", "max"])
    names = {k: f"{lo:%Y-%m-%d} to {hi:%d %b}" for k, (lo, hi) in rng_.iterrows()}
    return df.assign(month=key.map(names)), unit


def make_sample(df, per_month, focus, seed):
    rng = random.Random(seed)
    months = sorted(df["month"].unique())
    per = max(10, min(per_month, MAX_SAMPLE // max(1, len(months))))
    parts, plan = [], []
    for m in months:
        mdf = df[df["month"] == m]
        s = sample_month(mdf, per, focus, rng)
        parts.append(s)
        row = {"Period": m}
        for st_ in range(1, 6):
            row[f"{st_}★ all → read"] = f"{(mdf.stars == st_).sum()} → {(s.stars == st_).sum()}"
        row["Total"] = f"{len(mdf)} → {len(s)}"
        plan.append(row)
    return pd.concat(parts).reset_index(drop=True), pd.DataFrame(plan), per


# ---------------------------------------------------------------- AI steps
def discover_themes(texts: list, apps: str):
    random.Random(7).shuffle(texts)
    pick = [t[:300] for t in texts[:100]]
    p = f"""Here are {len(pick)} random user reviews of: {apps}.
Find the 8 to 14 themes that best cover what users complain about and what they praise.
Make them specific (for example "Late delivery", not "Bad experience"). If several apps are listed, use themes that apply to all of them.
Return ONLY a JSON array: [{{"key":"snake_case_key","label":"Short label (max 4 words)","kind":"pain" or "love","desc":"one-line definition used to tag reviews"}}]
Reviews:
{json.dumps(pick, ensure_ascii=False)}"""
    res = ask_ai(p)
    themes = {}
    for t in res if isinstance(res, list) else []:
        k = re.sub(r"[^a-z0-9_]", "_", str(t.get("key", "")).lower())[:30]
        if re.match(r"^[a-z]", k) and k not in themes and k != "other":
            themes[k] = {"label": str(t.get("label", k))[:40],
                         "kind": "love" if t.get("kind") == "love" else "pain",
                         "desc": str(t.get("desc", ""))[:160]}
    if len(themes) < 3:
        raise AIError("The AI could not find themes. Please try again.")
    themes["other"] = {"label": "Other", "kind": "pain", "desc": "none of the above"}
    return themes


def tag_reviews(sample: pd.DataFrame, app: str, themes: dict, progress):
    keys = "\n".join(f"- {k}: {v['desc']}" for k, v in themes.items())
    recs = sample.to_dict("records")
    out = {}
    for i in range(0, len(recs), BATCH):
        chunk = recs[i:i + BATCH]
        progress(i / len(recs), f"AI is reading reviews {i + 1}–{i + len(chunk)} of {len(recs)} for {app}...")
        p = f"""You tag user reviews of the app "{app}".
Allowed theme keys:
{keys}
For EACH review return: {{"id": same id, "themes": [all keys that clearly apply; several allowed; "other" only if none fit], "churn": true if the user will stop using it, switched app, or tells others to avoid it, "quote": the shortest phrase copied EXACTLY from the review (max 12 words) showing the main theme}}
Judge by the text, not only the stars. Return ONLY a JSON array.
Reviews:
{json.dumps([{"id": r["id"], "stars": r["stars"], "text": r["text"][:800]} for r in chunk], ensure_ascii=False)}"""
        res = ask_ai(p)
        for a in res if isinstance(res, list) else []:
            if isinstance(a, dict) and "id" in a:
                out[str(a["id"])] = a
    rows = []
    for r in recs:
        a = out.get(str(r["id"]), {})
        th = [k for k in dict.fromkeys(a.get("themes") or []) if k in themes] or ["other"]
        q = str(a.get("quote") or "")
        rows.append({**r, "themes": th, "churn": bool(a.get("churn")), "quote": q,
                     "quote_ok": bool(q) and q.lower() in r["text"].lower()})
    return pd.DataFrame(rows)


def low(df):
    return df[df["stars"] <= 2]


def wshare(df: pd.DataFrame, mask) -> float:
    w = df["weight"].sum()
    return float(df.loc[mask, "weight"].sum() / w) if w else 0.0


def has(df, k):
    return df["themes"].apply(lambda t: k in t)


def recommend(app, tagged, themes, months):
    pains = sorted([k for k, v in themes.items() if v["kind"] == "pain" and k != "other"],
                   key=lambda k: -wshare(tagged, has(tagged, k)))[:6]
    brief = []
    for k in pains:
        ex = tagged[has(tagged, k)].head(4)
        item = {"theme": themes[k]["label"], "share_of_all_reviews": f"{wshare(tagged, has(tagged, k)):.0%}",
                "share_of_1_2_star_reviews": f"{wshare(low(tagged), has(low(tagged), k)):.0%}",
                "reviews_read_with_theme": int(has(tagged, k).sum()),
                "examples": [{"id": r.id, "quote": r.quote} for r in ex.itertuples()]}
        if len(months) > 1:
            item["by_period"] = {m: {"share": f"{wshare(tagged[tagged.month == m], has(tagged[tagged.month == m], k)):.0%}",
                                     "reviews_read": int(has(tagged[tagged.month == m], k).sum())} for m in months}
        brief.append(item)
    p = f"""You are a product manager at "{app}". Shares below were computed by code from user reviews; do not change them.
{json.dumps(brief, ensure_ascii=False)}
Recommend the 3 product fixes with the biggest impact. Only call a problem rising or falling if BOTH periods have at least 5 reviews read with that theme AND the share changes by at least 3 points; otherwise do not mention a trend for it.
Return ONLY JSON: {{"headline":"one sentence with a number from the data","fixes":[{{"title":"short","why":"1-2 plain sentences","ids":["review ids from the examples"],"metric":"one metric to track"}}]}}"""
    try:
        rec = ask_ai(p)
        ok = set(tagged["id"])
        for f in rec.get("fixes", []):
            f["ids"] = [i for i in f.get("ids", []) if i in ok]
        return rec
    except Exception:
        return None


# ---------------------------------------------------------------- page
st.title("📊 App Review Copilot")
st.write("Type any Play Store app. The website collects its recent reviews, reads a fair sample with AI, "
         "and shows what users complain about, how it changes over time, and what to fix first.")

with st.sidebar:
    st.header("Settings")
    mode = st.radio("What do you want?", ["Analyze one app", "Compare apps"])
    months = st.slider("Months of reviews", 1, 6, 3)
    per_month = st.slider("Reviews the AI reads per month or week (per app)", 30, 200, 120, step=10,
                          help="More = more accurate, but slower and uses more of the free AI limit.")
    focus = st.toggle("Read extra 1★–2★ reviews", value=True,
                      help="Complaints are rare but explain problems. Percentages are weighted back so they stay fair.")
    st.caption("Reviews: Google Play, India, English. Data refreshes every 6 hours.")

if mode == "Analyze one app":
    names = [st.text_input("App name", placeholder="For example: Tata 1mg, Swiggy, PhonePe")]
else:
    raw = st.text_input("App names, separated by commas (2 to 4)",
                        placeholder="For example: Tata 1mg, PharmEasy, Apollo 247")
    names = [n.strip() for n in raw.split(",") if n.strip()][:4]

go = st.button("Analyze", type="primary")

if go:
    names = [n for n in names if n and n.strip()]
    if not names or (mode == "Compare apps" and len(names) < 2):
        st.warning("Please enter " + ("one app name." if mode == "Analyze one app" else "at least 2 app names."))
        st.stop()
    bar = st.progress(0.0, "Finding the apps...")
    try:
        apps = []
        for n in names:
            a = find_app(n)
            if not a:
                st.error(f"No Play Store app found for “{n}”.")
                st.stop()
            bar.progress(0.05, f"Collecting reviews of {a['title']}...")
            df, unit = add_period(collect(a["id"], months))
            if len(df) < 10:
                st.error(f"Too few reviews found for {a['title']} in the last {months} months.")
                st.stop()
            apps.append({**a, "df": df, "unit": unit})

        seed = 2026
        for a in apps:
            a["sample"], a["plan"], a["per"] = make_sample(a["df"], per_month, focus, seed)

        bar.progress(0.1, "AI is finding the themes...")
        pool = [t for a in apps for t in a["df"]["text"].tolist()]
        themes = discover_themes(pool, ", ".join(a["title"] for a in apps))

        for j, a in enumerate(apps):
            def prog(f, msg, j=j):
                bar.progress(min(0.95, 0.15 + 0.8 * (j + f) / len(apps)), msg)
            a["tagged"] = tag_reviews(a["sample"], a["title"], themes, prog)
        if len(apps) == 1:
            bar.progress(0.97, "AI is writing the top fixes...")
            apps[0]["rec"] = recommend(apps[0]["title"], apps[0]["tagged"],
                                       themes, sorted(apps[0]["tagged"].month.unique()))
        bar.empty()
        st.session_state["result"] = {"apps": apps, "themes": themes, "mode": mode,
                                      "months": months, "focus": focus}
    except AIError as e:
        bar.empty()
        st.error(str(e))
        st.stop()
    except Exception as e:
        bar.empty()
        st.error(f"Something went wrong while collecting reviews: {str(e)[:200]}")
        st.stop()

res = st.session_state.get("result")
if not res:
    st.info("Results will show here.")
    st.stop()

apps, themes = res["apps"], res["themes"]
pain_keys = [k for k, v in themes.items() if v["kind"] == "pain" and k != "other"]
love_keys = [k for k, v in themes.items() if v["kind"] == "love"]


def data_note(a):
    d = a["df"]
    since = dt.date.today() - dt.timedelta(days=30 * res["months"])
    first = dt.date.fromisoformat(d.date.min())
    if len(d) >= MAX_PER_APP and first > since + dt.timedelta(days=2):
        days = max(1, (dt.date.fromisoformat(d.date.max()) - first).days + 1)
        st.warning(f"{a['title']} gets about {len(d) // days:,} reviews a day. The site collects at most "
                   f"{MAX_PER_APP:,} reviews per app, so these results cover only the last {days} days "
                   f"({first} onwards), not {res['months']} months.")
    with st.expander(f"Which reviews were used for {a['title']}?", expanded=len(apps) == 1):
        st.write(f"**{len(d):,} reviews** collected from Google Play, dated {d.date.min()} to {d.date.max()}. "
                 f"The AI read **{len(a['sample'])}**: up to {a['per']} random reviews per {a['unit']}"
                 + (", with extra 1★–2★ reviews." if res["focus"] else f", keeping each {a['unit']}'s star mix.")
                 + " Each review read counts for the reviews it stands for, so the percentages stay fair.")
        st.dataframe(a["plan"], hide_index=True, width="stretch")


def share_table(t, keys):
    return pd.DataFrame([{"Theme": themes[k]["label"], "Share": wshare(t, has(t, k)),
                          "Share of 1–2★": wshare(low(t), has(low(t), k)),
                          "Reviews read": int(has(t, k).sum())} for k in keys]
                        ).sort_values(["Share of 1–2★", "Share"], ascending=False)


def fit(n_rows):
    """Table height that shows every row (no inner scrolling)."""
    return 38 + 35 * n_rows


def unhappy_share(t, k):
    return wshare(low(t), has(low(t), k))


def bar(df, col, title):
    """Horizontal bars, biggest first, % axis, full labels."""
    d = df[df[col] > 0][["Theme", col]]
    if d.empty:
        st.caption("Nothing found.")
        return
    c = (alt.Chart(d).mark_bar()
         .encode(y=alt.Y("Theme:N", sort="-x", title=None, axis=alt.Axis(labelLimit=320, labelOverlap=False)),
                 x=alt.X(f"{col}:Q", title=title, axis=alt.Axis(format=".0%")),
                 tooltip=["Theme", alt.Tooltip(f"{col}:Q", format=".0%")])
         .properties(height=36 * len(d) + 50))
    st.altair_chart(c, use_container_width=True)


def show_quotes(t, keys):
    for k in keys:
        sub = t[has(t, k)]
        if sub.empty:
            continue
        with st.expander(f"{themes[k]['label']} — {unhappy_share(t, k):.0%} of unhappy users · "
                         f"{wshare(t, has(t, k)):.0%} of all · {len(sub)} reviews read"):
            for r in sub.head(6).itertuples():
                flag = "" if r.quote_ok else "  ⚠️ quote not verified"
                st.markdown(f"`{r.id} · {r.stars}★ · {r.month}` “{r.quote or r.text[:100]}”{flag}")


if res["mode"] == "Analyze one app":
    a = apps[0]
    t = a["tagged"]
    c1, c2 = st.columns([1, 6])
    if a.get("icon"):
        c1.image(a["icon"], width=64)
    c2.subheader(a["title"])
    data_note(a)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Reviews collected", f"{len(a['df']):,}")
    k2.metric("Mention a problem", f"{wshare(t, t.themes.apply(lambda x: any(k != 'other' and themes[k]['kind'] == 'pain' for k in x))):.0%}",
              help="Share of all reviews that mention at least one problem. Reviews with no clear topic are not counted.")
    k3.metric("At risk of leaving", f"{wshare(t, t.churn):.0%}")
    k4.metric("Unverified quotes", int((~t.quote_ok).sum()),
              help="Quotes the AI gave that could not be found word for word in the review.")
    rec = a.get("rec")
    if rec and rec.get("headline"):
        st.markdown(f"### {rec['headline']}")
    order = sorted(pain_keys, key=lambda k: (-unhappy_share(t, k), -wshare(t, has(t, k))))

    if rec and rec.get("fixes"):
        st.markdown("#### Top 3 fixes")
        byid = t.set_index("id")
        for i, f in enumerate(rec["fixes"][:3], 1):
            st.markdown(f"**{i}. {f.get('title', '')}** — {f.get('why', '')}")
            ev = [byid.loc[x] for x in f.get("ids", []) if x in byid.index][:2]
            lines = [f"> {r.stars}★ “{r.quote or r.text[:100]}”" for r in ev]
            st.markdown("\n\n".join(lines) + (f"\n\n" if lines else "") +
                        f"<small>Measure it with: {f.get('metric', '')}</small>", unsafe_allow_html=True)

    st.markdown("#### What users complain about")
    st.caption("Most reviews are short 5★ ones like \"good app\", so problems look small as a share of all reviews. "
               "The chart shows how big each problem is among unhappy (1–2★) users.")
    pt = share_table(t, pain_keys)
    bar(pt, "Share of 1–2★", "% of unhappy (1–2★) reviews that mention it")
    st.dataframe(pt.assign(**{"Share of all reviews": pt["Share"].map(lambda x: f"{x:.0%}"),
                              "Share of 1–2★ reviews": pt["Share of 1–2★"].map(lambda x: f"{x:.0%}")})
                 [["Theme", "Share of 1–2★ reviews", "Share of all reviews", "Reviews read"]],
                 hide_index=True, width="stretch", height=fit(len(pt)))
    st.markdown("**Read what users say**")
    show_quotes(t, order)

    months_list = sorted(t.month.unique())
    if len(months_list) > 1:
        st.markdown("#### Week by week" if a["unit"] == "week" else "#### Month by month")
        st.caption("Share of reviews, with the number of reviews the AI read in brackets. "
                   "When the number is below 5, a change can be chance, so it is marked ⚪.")
        rows = []
        for k in sorted(pain_keys + love_keys, key=lambda k: (themes[k]["kind"] != "pain", -wshare(t, has(t, k)))):
            row = {"Theme": themes[k]["label"]}
            for m in months_list:
                tm = t[t.month == m]
                n = int(has(tm, k).sum())
                row[m] = f"{wshare(tm, has(tm, k)):.0%} ({n})" + (" ⚪" if n < 5 else "")
            rows.append(row)
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=fit(len(rows)))

    st.markdown("#### What users love")
    bar(share_table(t, love_keys), "Share", "% of all reviews that mention it")

    with st.expander("Every review the AI read, with its tags"):
        view = t.assign(themes=t.themes.apply(lambda x: ", ".join(themes[k]["label"] for k in x)))
        st.dataframe(view[["id", "date", "stars", "text", "themes", "churn", "quote", "quote_ok", "weight"]],
                     hide_index=True, width="stretch")
        st.download_button("Download as CSV", view.to_csv(index=False), f"{a['id']}_tagged.csv", "text/csv")

else:
    st.subheader("Which app do users complain about least?")
    for a in apps:
        data_note(a)
    chosen = st.multiselect("What matters to you? (pick problems to avoid)",
                            [themes[k]["label"] for k in pain_keys],
                            default=[themes[k]["label"] for k in pain_keys[:3]])
    sel = [k for k in pain_keys if themes[k]["label"] in chosen] or pain_keys
    score = []
    for a in apps:
        t = a["tagged"]
        any_sel = t["themes"].apply(lambda x: any(k in x for k in sel))
        score.append({"App": a["title"], "Complaint score": wshare(t, any_sel),
                      "Play Store rating": round(a.get("score") or 0, 1),
                      "Reviews collected": len(a["df"])})
    sc = pd.DataFrame(score).sort_values("Complaint score").reset_index(drop=True)
    sc.insert(0, "Rank", [f"{i + 1}" for i in range(len(sc))])
    st.markdown(f"#### 🥇 Best for you: **{sc.iloc[0]['App']}**")
    st.caption("Out of every 100 reviews of the app, how many complain about at least one of the problems you picked "
               "(each review counted once). Lower is better. Based on what users report, not on official data.")
    sc["Complaints per 100 reviews"] = sc["Complaint score"].map(lambda x: f"{x * 100:.0f}")
    st.dataframe(sc[["Rank", "App", "Complaints per 100 reviews", "Play Store rating", "Reviews collected"]],
                 hide_index=True, width="stretch", height=fit(len(sc)))

    st.markdown("#### Problem by problem")
    rows = []
    for k in pain_keys + love_keys:
        row = {"Theme": ("👎 " if themes[k]["kind"] == "pain" else "👍 ") + themes[k]["label"]}
        for a in apps:
            row[a["title"]] = f"{wshare(a['tagged'], has(a['tagged'], k)):.0%}"
        rows.append(row)
    st.caption("Share of all reviews of each app that mention the problem.")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=fit(len(rows)))
    st.markdown("#### See the quotes")
    for a in apps:
        st.markdown(f"**{a['title']}**")
        show_quotes(a["tagged"], sorted(sel, key=lambda k: -unhappy_share(a["tagged"], k)))

st.divider()
st.caption("Built by Dharavathu Raghu (IIT Madras) as a product portfolio project. Not affiliated with any app. "
           "Reviews are public Google Play reviews; user names are never collected. Numbers are counted by code; "
           "the AI only tags reviews and suggests fixes.")
