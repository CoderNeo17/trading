from model import *
import json
from datetime import datetime
import pandas as pd
import os

# def log_dict(d):
#     with open("./data/2026-04-02/history.jsonl", "a") as f:
#         f.write(json.dumps(d) + "\n")

dir = f"./data/{datetime.now().strftime('%Y-%m-%d')}"
tick_file = f"{dir}/ticks.jsonl"

class logger:
    def __init__(self):
        os.makedirs("data", exist_ok=True)
        os.makedirs(dir, exist_ok=True)
        with open(tick_file, "a") as f:
            pass

    def tick(self,tick):
        with open(tick_file, "a") as f:
            f.write(json.dumps(tick) + "\n")
    
    def close(self):
        df = pd.read_json(tick_file, lines=True)
        df.to_parquet(f"{dir}/history.parquet")