"""Command line: python -m agent "question" [--session NAME]"""
import argparse
import logging

from agent.llm import get_llm
from agent.memory import get_pool, research

parser = argparse.ArgumentParser()
parser.add_argument("question")
parser.add_argument("--session", default="cli", help="same session = follow-up with earlier context")
args = parser.parse_args()
logging.basicConfig(level=logging.INFO, format="%(message)s")
with get_pool() as pool:
    print(research(args.question, args.session, get_llm(), pool)["markdown"])
