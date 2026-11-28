import os
import sys

# Make scripts/, the lap-analysis package and the CV worker importable from the tests
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path += [os.path.join(ROOT, "scripts"), os.path.join(ROOT, "services", "lap-analysis"),
             os.path.join(ROOT, "services", "cv-ai-worker")]
