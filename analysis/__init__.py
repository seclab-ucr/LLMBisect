"""
Code analysis module for vulnerability detection.
"""
from .critical_lines import (
    CriticalLinesAnalyzer,
    extract_critical_lines,
    CriticalLine,
)
from .function_parser import (
    FunctionParser,
    FunctionInfo,
    extract_functions_from_file,
)
from .evaluator import (
    Evaluator,
    EvaluationResult,
    evaluate_bisect_accuracy,
)

__all__ = [
    "CriticalLinesAnalyzer",
    "extract_critical_lines",
    "CriticalLine",
    "FunctionParser",
    "FunctionInfo",
    "extract_functions_from_file",
    "Evaluator",
    "EvaluationResult",
    "evaluate_bisect_accuracy",
]
