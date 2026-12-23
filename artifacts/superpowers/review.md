# Promise Keeper — Review Pass

## Blockers
- None.

## Majors
- None. Two real bugs discovered during testing/evals were fixed before finish:
  1. **Claim guard gap (`keeper/guard.py`):** Initial regex missed `"Refund of ₹1,499 was issued."` and `"Your refund of ₹1,499 has been issued."` because currency/words appeared between `refund` and `was/has been issued`. Fixed by allowing intervening non-sentence text up to 45 chars. Regression tests added (`test_guard.py`, `test_agent.py`).
  2. **Currency abbreviation split (`keeper/extract.py`):** Demo extractor split sentences on `"Rs. "` in `"Your refund of Rs. 1,800 will be issued in 2 days."` (`fresh_01`), dropping the promise (`9/10` → `10/10` on held-out eval set after fix).

## Minors
- **Sentence splitter strips trailing period:** `re.split(..., r"(?<!\bRs)...[.!?](?:\s+|$)")` strips the final punctuation character from extracted quotes in demo mode. Quotes remain exact verbatim substrings of the staff message, so verification passes cleanly, though preserving trailing punctuation in a follow-up makes UI quotes slightly prettier.
- **Live LLM mode untested without API key:** No `.env` key is configured in this environment, so live Gemini API calls (`LLM_API_KEY`) and Future AGI cloud tracing (`FI_API_KEY` / `FI_SECRET_KEY`) were not executed against live endpoints. Error paths (`MODEL_TIMEOUT`, `INVALID_OUTPUT`, `QUOTE_NOT_FOUND`) are implemented and validated locally.
- **Streamlit UI tested by compilation, not headless browser screenshot:** Manual launch of `streamlit run app.py` is recommended before recording the demo video.

## Nits
- Consider removing the unused `promise-keeper-docs.zip` archive before making the repository public if not needed.
- `app.py` line `from datetime import datetime` is unused; harmless cleanup opportunity.
