# Fact-Check Agent

Deployment-ready Streamlit app for the Product Management Trainee assessment.

## What it does

- Uploads a PDF.
- Extracts checkable factual claims.
- Searches live web evidence with Tavily.
- Uses Gemini's free-tier-friendly API to classify each claim as `Verified`, `Inaccurate`, or `False`.
- Shows corrected facts, reasoning, source URLs, and downloadable JSON.

## Local run

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Cloud deployment

1. Push this `factcheck_agent` folder to a GitHub repo.
2. Go to Streamlit Cloud and create a new app.
3. Select `app.py` as the entrypoint.
4. Add these secrets:

```toml
GEMINI_API_KEY = "your_gemini_key"
TAVILY_API_KEY = "your_tavily_key"
```

5. Deploy and submit the live URL.

## Suggested demo language

This app acts as a truth layer for marketing PDFs. It extracts stats, dates, financial figures, and technical claims, verifies them against live web evidence, and produces a source-backed report with corrected facts.
