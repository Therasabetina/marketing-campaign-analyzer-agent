import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple
from google import genai
from google.genai import types

OUTPUT_COLUMNS = [
    "case_id",
    "allocations_json",
    "unallocated_budget_usd",
    "decision_metrics_json",
    "creative_recommendations_json",
    "comparisons_json",
    "evidence_refs_json",
    "rationale",
]
MODEL_PRICING_PER_1M: Dict[str, Tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.5-flash": (0.30, 2.50),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-pro": (1.25, 10.00),
}

SYSTEM_INSTRUCTION = """You are a senior marketing analytics & media allocation agent.
Given a marketing request row (with budget_usd, as_of, objective, secondary_metric, secondary_limit_pct, etc.)
and retrieved evidence from campaign briefs and SQLite tables, produce a rigorous, compliant campaign plan.

Return ONLY a single valid JSON object with these exact top-level keys:
- "allocations_json": array of objects like {"ad_variant_id": "...", "scope": {"scope_id": "..."}, "allocation_usd": 55} (or [] if none)
- "unallocated_budget_usd": numeric remaining budget after allocations
- "decision_metrics_json": array of objects with "ad_variant_id", "scope", "primary", and "secondary"
- "creative_recommendations_json": array of objects with "ad_variant_id" (or null), "element", "proposed_change", and optional "reference"
- "comparisons_json": array of objects with "status" ("analyzed" or "proposed"), "comparison_id", "arms", "varied", "held_fixed", and "finding" or "decision_rule"
- "evidence_refs_json": array of objects with "source_id" and "detail"
- "rationale": concise explanation string

Rules:
1. Respect `as_of` as the evidence cutoff date; mark metrics whose settlement/reporting hasn't settled by `as_of` as `pending` or `unavailable` (never treat unsettled numbers as `confirmed`).
2. Only allocate budget to eligible scopes/ads, respecting limits, and ensure allocations + unallocated_budget_usd match budget_usd.
3. Every `_json` field must be a JSON array (`[]` if empty). Use `null` for unavailable values and `0` for a measured zero.
"""


class UsageTracker:
  def __init__(self, model_name: str):
    self.model_name = model_name
    self.calls = 0
    self.input_tokens = 0
    self.output_tokens = 0

  def record(self, usage_metadata: Any) -> None:
    self.calls += 1
    if not usage_metadata:
      return
    in_tok = getattr(usage_metadata, "prompt_token_count", 0) or 0
    out_tok = getattr(usage_metadata, "candidates_token_count", 0) or 0
    self.input_tokens += int(in_tok)
    self.output_tokens += int(out_tok)

  def estimated_cost_usd(self) -> float:
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(self.model_name, (0.30, 2.50))
    return (self.input_tokens / 1_000_000.0) * in_rate + (
        self.output_tokens / 1_000_000.0
    ) * out_rate


def create_client(api_key: Optional[str] = None) -> genai.Client:
  key = (
      api_key
      or os.environ.get("GEMINI_API_KEY")
      or os.environ.get("GOOGLE_API_KEY")
  )
  if not key:
    raise RuntimeError(
        "Missing GEMINI_API_KEY environment variable. Set it with: $env:GEMINI_API_KEY='...'"
    )
  return genai.Client(api_key=key)


def _extract_json_dict(raw_text: str) -> Dict[str, Any]:
  text = (raw_text or "").strip()
  if text.startswith("```"):
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
  try:
    data = json.loads(text)
    if isinstance(data, dict):
      return data
  except json.JSONDecodeError:
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
      data = json.loads(match.group(0))
      if isinstance(data, dict):
        return data
  raise ValueError("Model response did not contain a valid JSON object.")


def _as_list(val: Any) -> List[Dict[str, Any]]:
  if isinstance(val, list):
    return [x if isinstance(x, dict) else {"value": x} for x in val]
  return []


def generate_plan_row(
    client: genai.Client,
    model_name: str,
    evidence: Dict[str, Any],
    tracker: UsageTracker,
) -> Dict[str, Any]:
  req = evidence["request"]
  case_id = str(req.get("case_id", ""))

  prompt = (
      "Create the campaign allocation plan JSON for this request and evidence.\n\n"
      f"EVIDENCE_JSON:\n{json.dumps(evidence, default=str)}"
  )

  response = client.models.generate_content(
      model=model_name,
      contents=prompt,
      config=types.GenerateContentConfig(
          system_instruction=SYSTEM_INSTRUCTION,
          temperature=0.1,
          response_mime_type="application/json",
      ),
  )
  tracker.record(getattr(response, "usage_metadata", None))

  data = _extract_json_dict(response.text or "")
  allocs = _as_list(data.get("allocations_json"))
  budget = float(req.get("budget_usd") or 0.0)
  total_alloc = sum(float(x.get("allocation_usd") or 0.0) for x in allocs)

  if budget > 0:
    unalloc: Any = round(max(0.0, budget - total_alloc), 2)
  else:
    raw_unalloc = data.get("unallocated_budget_usd", 0)
    unalloc = round(float(raw_unalloc), 2) if isinstance(raw_unalloc, (int, float)) else 0

  def _dump(obj: List[Dict[str, Any]]) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)

  rationale = str(data.get("rationale") or "").strip()
  return {
      "case_id": case_id,
      "allocations_json": _dump(allocs),
      "unallocated_budget_usd": unalloc,
      "decision_metrics_json": _dump(_as_list(data.get("decision_metrics_json"))),
      "creative_recommendations_json": _dump(
          _as_list(data.get("creative_recommendations_json"))
      ),
      "comparisons_json": _dump(_as_list(data.get("comparisons_json"))),
      "evidence_refs_json": _dump(_as_list(data.get("evidence_refs_json"))),
      "rationale": " ".join(rationale.split()),
  }