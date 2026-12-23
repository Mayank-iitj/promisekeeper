# Architecture
```mermaid
flowchart TD
  C[Chat] --> X[Extractor: model]
  X --> V{Quote and schema valid?}
  V -- no --> H[Human queue]
  V -- yes --> D[Date rules: code] --> L[(Promise ledger)]
  K[Simulated clock] --> R[Checker: code]
  L --> R
  O[(Order, refund, shipment, call records)] --> R
  R -- kept --> Done[Close]
  R -- broken or unknown --> A[Agent: chooses action, drafts update]
  A --> G{Claim check}
  G -- fail --> T[Safe template]
  G -- pass --> H
  T --> H
```
## Split of work
| Model does | Code does |
|---|---|
| Find promises in language | Dates |
| Choose among allowed actions | Kept/broken verdict |
| Draft the message | Claim check, state changes, sending |
## Proposed layout
    app.py            Streamlit screens
    keeper/llm.py     model client and tracing
    keeper/extract.py
    keeper/dates.py
    keeper/check.py
    keeper/agent.py
    keeper/guard.py   claim check
    keeper/db.py
    tests/
    data/
## Tracing setup (call before creating the client)
```python
from fi_instrumentation import register
from fi_instrumentation.fi_types import ProjectType
from traceai_openai import OpenAIInstrumentor
provider = register(project_name="promise-keeper", project_type=ProjectType.OBSERVE)
OpenAIInstrumentor().instrument(tracer_provider=provider)
```
This traces model calls. Add manual spans for record checks and the claim check so a full run is visible.
