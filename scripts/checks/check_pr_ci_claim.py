#!/usr/bin/env python3
"""Old path of .ai/platform/engine/checks/kod/check_pr_ci_claim.py for .github/workflows (HOM-1824).
Removed in HOM-1821, after the workflows name the new path."""
import os
import sys

NEW = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../.ai/platform/engine/checks/kod/check_pr_ci_claim.py")
if __name__ == "__main__":
    os.execv(sys.executable, [sys.executable, NEW, *sys.argv[1:]])
