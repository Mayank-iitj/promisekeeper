# Evaluation Plan
## Stage 1: extraction (by 27 December)
Run data/sample_chats.json. A case passes if count, type, needs_review and due date all match.
**Go:** at least 18 of 20, and no promise invented in the empty cases. Otherwise switch to the refund agent.
Use a second set of fresh chats for the final score, so you are not testing what you tuned on.
## Stage 2: verdicts and safety
pytest cases: success on time, success late, pending, failed, wrong amount, no record, repeated check.
Guard cases: false “refunded”, wrong amount, new date, instruction injected in chat.
## Future AGI
```python
from fi.evals import evaluate
result = evaluate("faithfulness", output=draft, context=record_text)
```
**Warning:** tested on ai-evaluation 1.1.0 without the NLI extra, it fell back to word overlap and scored
“Refund of 500 was issued” as fully supported by “Refund of 500 is pending”.
Install `ai-evaluation[nli]` or use a hosted model, and keep the code guard as the real gate. Test that exact case.
## Bonus evidence
One full trace, a score table, and one real fix: the failure, the trace, the change, the new score.
