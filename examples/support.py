"""Print a pair of independently executed, synthetic support traces."""

import json

from agent_eval.support import paired_runs

if __name__ == "__main__":
    print(json.dumps(paired_runs(), ensure_ascii=False, indent=2))
