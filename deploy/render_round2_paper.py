"""Render the V7 manuscript using the retained V6 course-paper format."""
from pathlib import Path
import argparse
import runpy

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--docx-only', action='store_true', help='Compatibility option; Word output is always generated.')
parser.parse_args()
root = Path(__file__).resolve().parents[1]
module = runpy.run_path(str(root / 'paper/tools/build_v7_course_format.py'))
module['build']()
