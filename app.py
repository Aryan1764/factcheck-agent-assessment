import json
import os
import re
from typing import Any

import requests
import streamlit as st
from pypdf import PdfReader


APP_TITLE = "Fact-Check Agent"
GEMINI_MODEL = "gemini-2.5-flash"


st.set_page_config(page_title=APP_TITLE, page_icon="check", layout="wide")


def get_secret(name: str, fallback: str = "") -> str:
    try:
        return st.secrets.get(name, fallback)
    except Exception:
        return fallback


def normalize_json(text: str) -> Any:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned, flags=re.I).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    return json.loads(cleaned)


def extract_pdf_text(uploaded_file) -> str:
    reader = PdfReader(uploaded_file)
    pages = []
    for idx, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            pages.append(f"[Page {idx}]\n{text}")
    return "\n\n".join(pages).strip()


def gemini_generate(api_key: str, prompt: str, temperature: float = 0.1) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
        },
    }
    response = requests.post(url, json=payload, timeout=60)
    response.raise_for_status()
    data = response.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]


def extract_claims(gemini_key: str, text: str) -> list[dict[str, Any]]:
    prompt = f"""
You are a precise fact-checking analyst. Extract only claims from the PDF text that can be checked against public web sources.

Prioritize:
- statistics, percentages, rankings, counts, money values
- dated claims
- technical or market claims
- company/product claims

Ignore generic opinions and vague marketing phrases.

Return strict JSON only:
[
  {{
    "claim": "exact claim in plain English",
    "claim_type": "statistic|date|financial|technical|market|other",
    "why_checkable": "short reason",
    "search_query": "best web search query for verifying this claim"
  }}
]

PDF text:
{text[:45000]}
"""
    content = gemini_generate(gemini_key, prompt, temperature=0.1) or "[]"
    data = normalize_json(content)
    return data[:12] if isinstance(data, list) else []


def tavily_search(query: str, api_key: str) -> list[dict[str, str]]:
    if not api_key:
        return []
    response = requests.post(
        "https://api.tavily.com/search",
        json={
            "api_key": api_key,
            "query": query,
            "search_depth": "advanced",
            "include_answer": True,
            "include_raw_content": False,
            "max_results": 5,
        },
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    results = payload.get("results", [])
    return [
        {
            "title": item.get("title", ""),
            "url": item.get("url", ""),
            "content": item.get("content", ""),
        }
        for item in results
    ]


def verify_claim(
    gemini_key: str, claim: dict[str, Any], evidence: list[dict[str, str]]
) -> dict[str, Any]:
    evidence_text = "\n\n".join(
        f"Source {idx}\nTitle: {src['title']}\nURL: {src['url']}\nSnippet: {src['content']}"
        for idx, src in enumerate(evidence, start=1)
    )
    prompt = f"""
You are a rigorous fact checker. Verify the claim using only the provided web evidence.

Verdicts:
- Verified: evidence supports the claim closely.
- Inaccurate: claim is partly true but outdated, materially imprecise, or needs correction.
- False: evidence contradicts it or no reliable evidence supports it.

Return strict JSON only:
{{
  "verdict": "Verified|Inaccurate|False",
  "confidence": 0.0,
  "reason": "one short paragraph",
  "correct_fact": "corrected fact if inaccurate/false, otherwise restate verified fact",
  "sources": ["url1", "url2"]
}}

Claim:
{json.dumps(claim, ensure_ascii=False)}

Evidence:
{evidence_text}
"""
    content = gemini_generate(gemini_key, prompt, temperature=0) or "{}"
    data = normalize_json(content)
    if not isinstance(data, dict):
        return {}
    return data


def render_status_pill(verdict: str) -> str:
    colors = {
        "Verified": "#0f8a43",
        "Inaccurate": "#b26a00",
        "False": "#b42318",
    }
    color = colors.get(verdict, "#475467")
    return f"<span style='color:{color};font-weight:700'>{verdict}</span>"


st.title(APP_TITLE)
st.caption("Upload a PDF, extract checkable claims, verify them with live web evidence, and get a source-backed report.")

with st.sidebar:
    st.header("Keys")
    gemini_key = st.text_input(
        "Gemini API key",
        type="password",
        value=get_secret("GEMINI_API_KEY", os.getenv("GEMINI_API_KEY", "")),
    )
    tavily_key = st.text_input(
        "Tavily API key",
        type="password",
        value=get_secret("TAVILY_API_KEY", os.getenv("TAVILY_API_KEY", "")),
    )
    st.divider()
    max_claims = st.slider("Claims to verify", min_value=3, max_value=12, value=8)

uploaded = st.file_uploader("Upload PDF", type=["pdf"])

if uploaded:
    if not gemini_key:
        st.error("Add a free Gemini API key from Google AI Studio to extract and verify claims.")
        st.stop()
    if not tavily_key:
        st.warning("Add a Tavily API key for live web verification. The app needs live search for final evaluation.")
        st.stop()

    with st.spinner("Reading PDF..."):
        pdf_text = extract_pdf_text(uploaded)

    if not pdf_text:
        st.error("No selectable text found in this PDF. Try a text-based PDF instead of a scanned image.")
        st.stop()

    with st.expander("Extracted PDF text preview"):
        st.text(pdf_text[:5000])

    if st.button("Run fact check", type="primary"):
        with st.spinner("Extracting checkable claims..."):
            claims = extract_claims(gemini_key, pdf_text)[:max_claims]

        if not claims:
            st.warning("No checkable factual claims were found.")
            st.stop()

        rows = []
        progress = st.progress(0)
        for idx, claim in enumerate(claims, start=1):
            with st.spinner(f"Checking claim {idx}/{len(claims)}..."):
                evidence = tavily_search(claim["search_query"], tavily_key)
                result = verify_claim(gemini_key, claim, evidence)
                rows.append(
                    {
                        "Claim": claim.get("claim", ""),
                        "Type": claim.get("claim_type", ""),
                        "Verdict": result.get("verdict", "False"),
                        "Confidence": result.get("confidence", 0),
                        "Correct fact": result.get("correct_fact", ""),
                        "Reason": result.get("reason", ""),
                        "Sources": "\n".join(result.get("sources", [])),
                    }
                )
            progress.progress(idx / len(claims))

        st.subheader("Fact-check report")
        for row in rows:
            with st.container(border=True):
                st.markdown(f"**Claim:** {row['Claim']}")
                st.markdown(f"**Verdict:** {render_status_pill(row['Verdict'])}", unsafe_allow_html=True)
                st.write(f"**Correct fact:** {row['Correct fact']}")
                st.write(f"**Reason:** {row['Reason']}")
                if row["Sources"]:
                    st.write("**Sources:**")
                    for source in row["Sources"].splitlines():
                        st.markdown(f"- {source}")

        st.download_button(
            "Download JSON report",
            data=json.dumps(rows, indent=2, ensure_ascii=False),
            file_name="factcheck_report.json",
            mime="application/json",
        )
else:
    st.info("Upload a PDF to begin.")
