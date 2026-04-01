import json
from collections import deque
import datetime
import numpy as np

def serialize(obj):
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj

    elif isinstance(obj, dict):
        return {k: serialize(v) for k, v in obj.items()}

    elif isinstance(obj, (list, tuple, set, deque)):
        return [serialize(v) for v in obj]

    elif isinstance(obj, datetime.datetime):
        return obj.isoformat()

    elif isinstance(obj, np.ndarray):
        return obj.tolist()

    elif hasattr(obj, "__dict__"):
        return serialize(obj.__dict__)

    else:
        return str(obj)


def dump_json(obj, filename):
    with open(filename, "w") as f:
        json.dump(serialize(obj), f, indent=2)