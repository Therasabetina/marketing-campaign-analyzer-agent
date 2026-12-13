# Marketing Campaign Analyzer & Budget Planning Agent

An agentic Python batch pipeline built with `google-genai` (`gemini-3.5-flash-lite`) that analyzes marketing campaign issues, gathers case-level evidence, and plans structured marketing and budget allocations.

## How It Works
- **Marketing Analyzer Role:** Diagnoses marketing campaign issues and plans budgets across cases.
- **Runs via Code / CLI:** It runs from Python scripts rather than a visual UI.

## Key Files
- `code/run.py` — Runs the batch pipeline and writes output.
- `code/agent.py` — Uses Gemini to analyze issues and plan budgets.
- `code/tools.py` — Gathers evidence for each case.
- `code/evaluator.py` — Checks and evaluates the results.
- `evaluation/` — Evaluation and usage reports.

## Setup
```powershell
pip install google-genai
$env:GEMINI_API_KEY="your_api_key_here"
python code/run.py