import os
import sys

# Make scripts/ and the lap-analysis package importable from the tests
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path += [os.path.join(ROOT, "scripts"), os.path.join(ROOT, "services", "lap-analysis")]
