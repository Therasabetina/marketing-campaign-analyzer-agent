import json
import os
from typing import Any, Dict, List
import pandas as pd
from agent import UsageTracker


def evaluate_rows(
    requests_df: pd.DataFrame,
    output_df: pd.DataFrame,
) -> List[Dict[str, Any]]:
  out_by_id = {
      str(r["case_id"]): r for _, r in output_df.iterrows()
  }
  results: List[Dict[str, Any]] = []

  for _, req in requests_df.iterrows():
    cid = str(req["case_id"])
    budget = float(req.get("budget_usd") or 0.0)
    row = out_by_id.get(cid)

    issues: List[str] = []
    if row is None:
      results.append({
          "case_id": cid,
          "verdict": "FAIL",
          "reason": "Missing output row for case_id.",
      })
      continue

    # Parse JSON columns
    parsed_cols: Dict[str, Any] = {}
    for col in [
        "allocations_json",
        "decision_metrics_json",
        "creative_recommendations_json",
        "comparisons_json",
        "evidence_refs_json",
    ]:
      try:
        val = json.loads(row[col])
        if not isinstance(val, list):
          issues.append(f"{col} is not a JSON array.")
        parsed_cols[col] = val
      except Exception as exc:
        issues.append(f"Invalid JSON in {col}: {exc}")
        parsed_cols[col] = []

    # Check budget consistency
    allocs = parsed_cols.get("allocations_json", [])
    alloc_sum = sum(float(a.get("allocation_usd") or 0.0) for a in allocs if isinstance(a, dict))
    unalloc = float(row.get("unallocated_budget_usd") or 0.0)
    if alloc_sum < -1e-6 or unalloc < -1e-6:
      issues.append("Negative allocation or unallocated budget.")
    if budget > 0 and abs((alloc_sum + unalloc) - budget) > 1.0:
      issues.append(
          f"Allocations ({alloc_sum}) + unallocated ({unalloc}) != budget ({budget})."
      )

    # Check evidence refs present when allocations exist
    ev_refs = parsed_cols.get("evidence_refs_json", [])
    if allocs and not ev_refs:
      issues.append("Allocations present without evidence_refs_json.")

    # Check rationale
    rationale = str(row.get("rationale") or "").strip()
    if not rationale:
      issues.append("Empty rationale.")

    verdict = "PASS" if not issues else "WARN"
    results.append({
        "case_id": cid,
        "verdict": verdict,
        "reason": "; ".join(issues) if issues else "Valid JSON structure, budget math, and grounded evidence.",
    })

  return results


def write_evaluation_reports(
    repo_root: str,
    eval_results: List[Dict[str, Any]],
    tracker: UsageTracker,
    num_requests: int,
) -> None:
  eval_dir = os.path.join(repo_root, "evaluation")
  os.makedirs(eval_dir, exist_ok=True)

  eval_path = os.path.join(eval_dir, "evaluation.md")
  lines = [
      "# Evaluation Report",
      "",
      f"- Total cases evaluated: {len(eval_results)}",
      f"- PASS: {sum(1 for r in eval_results if r['verdict'] == 'PASS')}",
      f"- WARN/FAIL: {sum(1 for r in eval_results if r['verdict'] != 'PASS')}",
      "",
      "| case_id | verdict | reason |",
      "| --- | --- | --- |",
  ]
  for r in eval_results:
    reason_clean = r["reason"].replace("|", "/")
    lines.append(f"| {r['case_id']} | {r['verdict']} | {reason_clean} |")

  with open(eval_path, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(lines) + "\n")

  total_tokens = tracker.input_tokens + tracker.output_tokens
  avg_tokens = (total_tokens / num_requests) if num_requests > 0 else 0.0
  est_cost = tracker.estimated_cost_usd()
  avg_cost = (est_cost / num_requests) if num_requests > 0 else 0.0

  usage_path = os.path.join(eval_dir, "usage_report.md")
  usage_lines = [
      "# Token Usage and Cost Report",
      "",
      "| Provider | Model | Calls | Input Tokens | Output Tokens | Total Tokens | Estimated Cost (USD) |",
      "| --- | --- | --- | --- | --- | --- | --- |",
      f"| Google Gemini | {tracker.model_name} | {tracker.calls} | {tracker.input_tokens} | {tracker.output_tokens} | {total_tokens} | ${est_cost:.4f} |",
      "",
      f"- Requests processed: {num_requests}",
      f"- Average tokens per request: {avg_tokens:.1f}",
      f"- Average estimated cost per request: ${avg_cost:.5f}",
  ]
  with open(usage_path, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(usage_lines) + "\n")