from model import *
import json
from datetime import datetime
import pandas as pd
import os

def log_dict(d):
    with open("history.jsonl", "a") as f:
        f.write(json.dumps(d) + "\n")

dir = f"logs/{datetime.now().strftime('%Y-%m-%d')}"
tick_file = f"./data/2026-03-30/ticks.jsonl"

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
        df = pd.read_json("./data/2026-03-30/ticks.jsonl", lines=True)
        df.to_parquet("history.parquet")
