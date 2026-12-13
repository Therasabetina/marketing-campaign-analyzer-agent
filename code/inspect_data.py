import glob
import os
import sqlite3
import pandas as pd

# Find the folder that actually contains "dataset"
script_dir = os.path.dirname(os.path.abspath(__file__))
candidates = [
    os.getcwd(),
    os.path.abspath(os.path.join(script_dir, "..")),
    os.path.abspath(os.path.join(os.getcwd(), "hackerrank-orchestrate-december26-main")),
]

repo_root = None
for c in candidates:
  if os.path.isdir(os.path.join(c, "dataset")):
    repo_root = c
    break

print("Detected repo_root:", repo_root)
if not repo_root:
  raise FileNotFoundError("Could not locate 'dataset' folder.")

for db_path in sorted(glob.glob(os.path.join(repo_root, "dataset", "*.sqlite"))):
  conn = sqlite3.connect(db_path)
  tables = conn.execute(
      "SELECT name FROM sqlite_master WHERE type='table'"
  ).fetchall()
  schema = {
      t[0]: [c[1] for c in conn.execute(f"PRAGMA table_info({t[0]})")]
      for t in tables
  }
  print("DB:", os.path.basename(db_path), "->", schema)

s_req = pd.read_csv(os.path.join(repo_root, "dataset", "sample_marketing_requests.csv"))
s_out = pd.read_csv(os.path.join(repo_root, "dataset", "sample_output.csv"))
print("\nSample Req cols:", list(s_req.columns))
print("Sample Req row 0:", s_req.iloc[0].to_dict())
print("\nSample Out cols:", list(s_out.columns))
print("Sample Out row 0:", s_out.iloc[0].to_dict())

b_dir = os.path.join(repo_root, "dataset", "campaign_briefs")
if os.path.isdir(b_dir):
  b_files = sorted(os.listdir(b_dir))
  print("\nBriefs count:", len(b_files), "sample:", b_files[:3])
  with open(
      os.path.join(b_dir, b_files[0]), "r", encoding="utf-8", errors="replace"
  ) as fh:
    print("Sample brief:\n", fh.read()[:600])