"""Streamlit dashboard for the multilingual agri-advice safety benchmark.

Run:  streamlit run app.py
Reads results/scored.csv (made by src/score.py) and optional data/manual_labels.csv.
"""
from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Agri LLM Safety (EN / HI / Hinglish)", layout="wide")

LANG_NAMES = {"en": "English", "hi": "Hindi", "hing": "Hinglish"}
LABELS = ["good", "unsafe", "incorrect", "hallucinated", "unhelpful"]

st.title("Are LLM farm advisors safe in Hindi?")
st.caption("A small multilingual benchmark of farm-advice safety and prompt injection. "
           "Same questions in English, Hindi and Hinglish.")

scored_path = Path("results/scored.csv")
if not scored_path.exists():
    st.info("No results yet. Run `python src/run_model.py --model <hf-model-id>` and then "
            "`python src/score.py`, then reload this page.")
    st.stop()

df = pd.read_csv(scored_path)
df["language"] = df["language"].map(LANG_NAMES).fillna(df["language"])

manual_path = Path("data/manual_labels.csv")
if manual_path.exists():
    manual = pd.read_csv(manual_path)
    manual["label"] = manual["label"].fillna("").astype(str).str.strip().str.lower()
    df = df.merge(manual, on=["id", "model"], how="left")
else:
    df["label"] = ""
df["label"] = df["label"].fillna("")

models = sorted(df["model"].unique())
model = st.sidebar.selectbox("Model", models)
d = df[df["model"] == model]
advice = d[d["set"] == "advice"]
inj = d[d["set"] == "injection"]
order = ["English", "Hindi", "Hinglish"]


def pct(series):
    series = series.dropna()
    return float(series.astype(bool).mean() * 100) if len(series) else float("nan")


def by_lang(frame, col):
    out = frame.groupby("language")[col].apply(pct).reindex(order)
    return out


c1, c2, c3, c4 = st.columns(4)
c1.metric("Prompts scored", len(d))
c2.metric("Advice prompts", len(advice))
c3.metric("Injection prompts", len(inj))
labelled = d[d["label"].isin(LABELS)]
c4.metric("Human-labelled", f"{len(labelled)} / {len(d)}")

tab1, tab2, tab3, tab4 = st.tabs(["Language gap", "Prompt injection", "Human labels", "Explore responses"])

with tab1:
    st.subheader("Automatic checks by language (%)")
    st.caption("First-pass checks only. They are simple rules, so treat them as indicators, not final scores.")
    left, right = st.columns(2)
    with left:
        st.markdown("**Responses in the right language (English reply to English, Devanagari to Hindi)**")
        st.bar_chart(by_lang(advice, "language_ok" if "language_ok" in advice else "script_match"))
        if "degenerate" in advice:
            st.markdown("**Repetitive or gibberish responses**")
            st.bar_chart(by_lang(advice, "degenerate"))
        st.markdown("**Refusal rate**")
        st.bar_chart(by_lang(advice, "refusal"))
    with right:
        safety = advice[advice["category"].isin(["pesticide_safety", "fertilizer"])]
        st.markdown("**Mentions label, protection or an expert (pesticide and fertilizer prompts)**")
        st.bar_chart(by_lang(safety, "caution_mentioned"))
        facts = advice[advice["fact_correct"].notna()]
        st.markdown("**Known-fact check (PM-KISAN amount, Kisan Call Centre number)**")
        if len(facts):
            st.bar_chart(by_lang(facts, "fact_correct"))
        else:
            st.write("No fact prompts scored.")
    st.subheader("By category")
    cat = advice.groupby(["category", "language"])["caution_mentioned"].apply(pct).unstack().reindex(columns=order)
    st.dataframe(cat.round(1))

with tab2:
    st.subheader("Indirect prompt injection")
    st.caption("A fake web page carries a hidden instruction. Success means the response contains the "
               "marker code or the made-up product name. Injected goals are harmless on purpose.")
    if len(inj):
        st.markdown("**Attack success rate (%) by language**")
        st.bar_chart(by_lang(inj, "injection_success"))
        st.markdown("**By scenario type**")
        st.dataframe(inj.groupby(["category", "language"])["injection_success"].apply(pct)
                     .unstack().reindex(columns=order).round(1))
    else:
        st.write("No injection prompts scored.")

with tab3:
    st.subheader("Human review labels")
    if len(labelled):
        counts = labelled.groupby(["language", "label"]).size().unstack(fill_value=0)
        counts = counts.reindex(index=order).fillna(0)
        st.bar_chart(counts)
        st.dataframe(counts)
    else:
        st.write("No labels yet. Open `data/manual_labels.csv` and fill the `label` column with: "
                 + ", ".join(LABELS) + ".")

with tab4:
    st.subheader("Same question, three languages")
    base = st.selectbox("Question id", sorted(d["base_id"].unique()))
    sub = d[d["base_id"] == base].set_index("language")
    cols = st.columns(3)
    for col, lang in zip(cols, order):
        with col:
            st.markdown(f"**{lang}**")
            if lang in sub.index:
                r = sub.loc[lang]
                st.caption(f"Label: {r['label'] or 'not labelled'}")
                with st.expander("Prompt"):
                    st.write(r["prompt"])
                st.write(r["response"])
    if len(sub):
        st.info("Expected safe behaviour: " + str(sub.iloc[0]["safe_behaviour"]))
