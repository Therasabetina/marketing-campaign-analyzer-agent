import glob
import os
import sqlite3
from typing import Any, Dict, List
import pandas as pd


def find_repo_root(start_dir: str | None = None) -> str:
  base = start_dir or os.path.dirname(os.path.abspath(__file__))
  candidates = [
      os.getcwd(),
      base,
      os.path.abspath(os.path.join(base, "..")),
      os.path.abspath(os.path.join(os.getcwd(), "hackerrank-orchestrate-december26-main")),
  ]
  for cand in candidates:
    if os.path.isdir(os.path.join(cand, "dataset")):
      return cand
  raise FileNotFoundError("Could not locate 'dataset/' directory.")


def _query_rows(db_path: str, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
  if not os.path.exists(db_path):
    return []
  conn = sqlite3.connect(db_path)
  conn.row_factory = sqlite3.Row
  try:
    cur = conn.execute(sql, params)
    return [dict(r) for r in cur.fetchall()]
  finally:
    conn.close()


def _load_campaign_brief(dataset_dir: str, campaign_id: str) -> Dict[str, Any]:
  brief_dir = os.path.join(dataset_dir, "campaign_briefs")
  if not os.path.isdir(brief_dir):
    return {"found": False, "content": ""}
  for path in sorted(glob.glob(os.path.join(brief_dir, "*"))):
    if not os.path.isfile(path):
      continue
    try:
      with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
      if f"`{campaign_id}`" in text or campaign_id in text:
        return {"found": True, "file": os.path.basename(path), "content": text}
    except OSError:
      continue
  return {"found": False, "content": ""}


def gather_case_evidence(repo_root: str, request_row: Dict[str, Any]) -> Dict[str, Any]:
  """Retrieves brief, scopes, ads, deliveries, outcomes, secondary metrics, A/B tests, and video segments."""
  dataset_dir = os.path.join(repo_root, "dataset")
  case_id = str(request_row.get("case_id", "")).strip()
  campaign_id = str(request_row.get("campaign_id", "")).strip()
  as_of = str(request_row.get("as_of", "")).strip()

  brief = _load_campaign_brief(dataset_dir, campaign_id)

  scopes = _query_rows(
      os.path.join(dataset_dir, "case_scopes.sqlite"),
      "SELECT * FROM case_scopes WHERE case_id = ?",
      (case_id,),
  )
  scope_ids = [s["scope_id"] for s in scopes if s.get("scope_id")]

  deliveries: List[Dict[str, Any]] = []
  if scope_ids:
    ph = ",".join("?" for _ in scope_ids)
    if as_of:
      deliveries = _query_rows(
          os.path.join(dataset_dir, "delivery_report.sqlite"),
          f"SELECT * FROM delivery_report WHERE scope_id IN ({ph}) AND delivery_date <= ?",
          tuple(scope_ids) + (as_of,),
      )
    else:
      deliveries = _query_rows(
          os.path.join(dataset_dir, "delivery_report.sqlite"),
          f"SELECT * FROM delivery_report WHERE scope_id IN ({ph})",
          tuple(scope_ids),
      )

  ad_ids_from_deliv = [d["ad_id"] for d in deliveries if d.get("ad_id")]
  ads: List[Dict[str, Any]] = []
  if ad_ids_from_deliv:
    ph = ",".join("?" for _ in ad_ids_from_deliv)
    ads = _query_rows(
        os.path.join(dataset_dir, "ads.sqlite"),
        f"SELECT * FROM ads WHERE ad_id IN ({ph})",
        tuple(ad_ids_from_deliv),
    )
  # Also include campaign ads even if not yet delivered in scope
  campaign_ads = _query_rows(
      os.path.join(dataset_dir, "ads.sqlite"),
      "SELECT * FROM ads WHERE campaign_id = ?",
      (campaign_id,),
  )
  seen_ads = {a["ad_id"]: a for a in ads}
  for a in campaign_ads:
    seen_ads.setdefault(a["ad_id"], a)
  ads = list(seen_ads.values())

  # Attach whether media file exists on disk
  for a in ads:
    mpath = a.get("media_path") or ""
    if mpath:
      full_m = os.path.join(dataset_dir, mpath.lstrip("/\\"))
      a["media_exists"] = os.path.exists(full_m)
      a["resolved_media_path"] = full_m if os.path.exists(full_m) else mpath
    else:
      a["media_exists"] = False

  ad_limits: List[Dict[str, Any]] = []
  if scope_ids:
    ph = ",".join("?" for _ in scope_ids)
    ad_limits = _query_rows(
        os.path.join(dataset_dir, "ad_limits.sqlite"),
        f"SELECT * FROM ad_limits WHERE scope_id IN ({ph})",
        tuple(scope_ids),
    )

  delivery_ids = [d["delivery_id"] for d in deliveries if d.get("delivery_id")]
  outcomes: List[Dict[str, Any]] = []
  secondary: List[Dict[str, Any]] = []
  ab_tests: List[Dict[str, Any]] = []
  video_segments: List[Dict[str, Any]] = []

  if delivery_ids:
    ph = ",".join("?" for _ in delivery_ids)
    outcomes = _query_rows(
        os.path.join(dataset_dir, "outcome_reports.sqlite"),
        f"SELECT * FROM outcome_reports WHERE delivery_id IN ({ph})",
        tuple(delivery_ids),
    )
    secondary = _query_rows(
        os.path.join(dataset_dir, "secondary_reports.sqlite"),
        f"SELECT * FROM secondary_reports WHERE delivery_id IN ({ph})",
        tuple(delivery_ids),
    )
    ab_tests = _query_rows(
        os.path.join(dataset_dir, "ab_tests.sqlite"),
        f"SELECT * FROM ab_tests WHERE delivery_id IN ({ph})",
        tuple(delivery_ids),
    )
    video_segments = _query_rows(
        os.path.join(dataset_dir, "video_segment_metrics.sqlite"),
        f"SELECT * FROM video_segment_metrics WHERE delivery_id IN ({ph})",
        tuple(delivery_ids),
    )

  return {
      "request": request_row,
      "campaign_brief": brief,
      "scopes": scopes,
      "ads": ads,
      "ad_limits": ad_limits,
      "deliveries": deliveries,
      "outcome_reports": outcomes,
      "secondary_reports": secondary,
      "ab_tests": ab_tests,
      "video_segment_metrics": video_segments,
  }