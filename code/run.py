import argparse
import json
import sys
import time
from pathlib import Path
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
CODE_DIR = Path(__file__).resolve().parent
if str(CODE_DIR) not in sys.path:
  sys.path.insert(0, str(CODE_DIR))

from agent import create_client, generate_plan_row
from evaluator import evaluate_rows
from tools import gather_case_evidence


class _NoOpTracker:

  def record(self, *args, **kwargs) -> None:
    pass


def _to_out_df(rows: list[dict]) -> pd.DataFrame:
  if not rows:
    return pd.DataFrame()
  cols: list[str] = []
  for r in rows:
    for k in r.keys():
      if k not in cols:
        cols.append(k)
  return pd.DataFrame(rows, columns=cols)


def parse_args() -> argparse.Namespace:
  parser = argparse.ArgumentParser(description="Run marketing agent pipeline.")
  parser.add_argument(
      "--sample",
      action="store_true",
      help="Run on dataset/sample_marketing_requests.csv instead of full marketing_requests.csv",
  )
  parser.add_argument(
      "--limit",
      type=int,
      default=0,
      help="Optional max number of rows to process (0 = all)",
  )
  parser.add_argument(
      "--model",
      type=str,
      default="gemini-3.5-flash-lite",
      help="Gemini model name",
  )
  return parser.parse_args()


def main() -> None:
  args = parse_args()
  repo_root = str(REPO_ROOT)

  csv_name = (
      "sample_marketing_requests.csv" if args.sample else "marketing_requests.csv"
  )
  csv_path = REPO_ROOT / "dataset" / csv_name
  out_path = REPO_ROOT / "output.csv"

  df = pd.read_csv(csv_path)
  if args.limit and args.limit > 0:
    df = df.head(args.limit)

  client = create_client()
  tracker = _NoOpTracker()

  rows = []
  done_ids = set()
  if out_path.exists():
    try:
      prev_df = pd.read_csv(out_path)
      if "case_id" in prev_df.columns and len(prev_df) > 0:
        rows = prev_df.to_dict(orient="records")
        done_ids = set(prev_df["case_id"].astype(str))
    except Exception:
      rows = []
      done_ids = set()

  total_target = len(df)
  for idx, (_, req_row) in enumerate(df.iterrows(), start=1):
    req_dict = req_row.to_dict()
    case_id_str = str(req_dict.get("case_id", ""))
    if case_id_str and case_id_str in done_ids:
      continue

    evidence = gather_case_evidence(repo_root, req_dict)

    plan_row = None
    for attempt in range(5):
      try:
        plan_row = generate_plan_row(client, args.model, evidence, tracker)
        break
      except Exception as e:
        err_str = str(e)
        is_retryable = (
            "503" in err_str
            or "429" in err_str
            or "RESOURCE_EXHAUSTED" in err_str
            or isinstance(e, json.JSONDecodeError)
            or "JSONDecodeError" in type(e).__name__
            or "Expecting property name" in err_str
            or "JSON" in err_str
        )
        if is_retryable and attempt < 4:
          if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
            time.sleep(60)
          else:
            time.sleep(2 * (attempt + 1))
          continue
        raise

    rows.append(plan_row)
    if "case_id" in plan_row:
      done_ids.add(str(plan_row["case_id"]))

    _to_out_df(rows).to_csv(
        out_path, index=False, encoding="utf-8", lineterminator="\n"
    )

    if idx % 10 == 0 or idx == total_target:
      print(
          f"Processed {idx}/{total_target} ({plan_row.get('case_id', '')}) |"
          f" Saved rows: {len(rows)}"
      )

    time.sleep(4.5)

  out_df = _to_out_df(rows)
  out_df.to_csv(out_path, index=False, encoding="utf-8", lineterminator="\n")
  print("Wrote:", out_path)

  eval_results = evaluate_rows(df, out_df)
  return eval_results


if __name__ == "__main__":
  main()