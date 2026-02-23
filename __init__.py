"""
LLM-Bisect: LLM-powered Bug-Inducing Commit Identification

A tool for identifying bug-inducing commits in the Linux kernel
using Large Language Models combined with git bisect techniques.
"""
from .config import Config, get_config, set_config
from .bisect import Bisector, BisectResult, bisect_vulnerability
from .llm import (
    determine_if_commit_introduces_vulnerability,
    determine_which_commit_introduces_vulnerability,
)
from .analysis import (
    extract_critical_lines,
    evaluate_bisect_accuracy,
)

__version__ = "1.0.0"
__author__ = "SymTool Team"

__all__ = [
    # Configuration
    "Config",
    "get_config",
    "set_config",
    # Main functionality
    "Bisector",
    "BisectResult",
    "bisect_vulnerability",
    # LLM functions
    "determine_if_commit_introduces_vulnerability",
    "determine_which_commit_introduces_vulnerability",
    # Analysis
    "extract_critical_lines",
    "evaluate_bisect_accuracy",
]
