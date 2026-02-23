"""
Evaluation utilities for bisect accuracy assessment.
"""
import logging
from typing import List, Dict, Optional
from dataclasses import dataclass, field
from multiprocessing import Pool

from ..config import get_config
from ..utils.git_utils import get_fix_tag, get_merge_commit, get_mainline_index
from ..utils.file_utils import load_json, save_json

logger = logging.getLogger(__name__)


@dataclass
class EvaluationResult:
    """Result of evaluating bisect accuracy."""
    total: int = 0
    correct: int = 0
    incorrect: int = 0
    
    # For version-based evaluation
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    
    incorrect_commits: List[str] = field(default_factory=list)
    
    @property
    def accuracy(self) -> float:
        if self.total == 0:
            return 0.0
        return self.correct / self.total
    
    @property
    def precision(self) -> float:
        if self.true_positives + self.false_positives == 0:
            return 0.0
        return self.true_positives / (self.true_positives + self.false_positives)
    
    @property
    def recall(self) -> float:
        if self.true_positives + self.false_negatives == 0:
            return 0.0
        return self.true_positives / (self.true_positives + self.false_negatives)
    
    @property
    def f1_score(self) -> float:
        if self.precision + self.recall == 0:
            return 0.0
        return 2 * (self.precision * self.recall) / (self.precision + self.recall)


class Evaluator:
    """Evaluates bisect results against ground truth."""
    
    def __init__(self, ground_truth_path: Optional[str] = None):
        self.ground_truth = {}
        if ground_truth_path:
            self.ground_truth = load_json(ground_truth_path, {})
    
    def evaluate_commit_accuracy(
        self,
        results: Dict[str, str],
    ) -> EvaluationResult:
        """
        Evaluate accuracy of identified bug-inducing commits.
        
        Args:
            results: Dictionary mapping patch_commit to identified inducing_commit
            
        Returns:
            EvaluationResult with accuracy metrics
        """
        eval_result = EvaluationResult()
        
        for patch_commit, inducing_commit in results.items():
            if patch_commit not in self.ground_truth:
                continue
            
            eval_result.total += 1
            ground_truth = self.ground_truth[patch_commit]
            
            if self._commits_match(inducing_commit, ground_truth):
                eval_result.correct += 1
            else:
                eval_result.incorrect += 1
                eval_result.incorrect_commits.append(patch_commit)
        
        return eval_result
    
    def evaluate_version_accuracy(
        self,
        results: Dict[str, str],
    ) -> EvaluationResult:
        """
        Evaluate based on number of vulnerable versions identified.
        
        Args:
            results: Dictionary mapping patch_commit to identified inducing_commit
            
        Returns:
            EvaluationResult with TP/FP/FN metrics
        """
        eval_result = EvaluationResult()
        
        for patch_commit, inducing_commit in results.items():
            if patch_commit not in self.ground_truth:
                continue
            
            ground_truth = self.ground_truth[patch_commit]
            
            tp, fp, fn = self._calculate_version_metrics(
                patch_commit, inducing_commit, ground_truth
            )
            
            eval_result.true_positives += tp
            eval_result.false_positives += fp
            eval_result.false_negatives += fn
            eval_result.total += 1
        
        return eval_result
    
    def _commits_match(self, commit1: Optional[str], commit2: str) -> bool:
        """Check if two commits refer to the same change."""
        if not commit1 or not commit2:
            return False
        
        # Direct match
        if commit1[:12] == commit2[:12]:
            return True
        
        # Check merge commits
        merged1 = get_merge_commit(commit1)
        merged2 = get_merge_commit(commit2)
        
        return merged1[:12] == merged2[:12]
    
    def _calculate_version_metrics(
        self,
        patch_commit: str,
        inducing_commit: Optional[str],
        ground_truth: str,
    ) -> tuple:
        """Calculate TP/FP/FN based on affected version count."""
        if not inducing_commit:
            fn = self._count_vulnerable_versions(patch_commit, ground_truth)
            return 0, 0, fn
        
        patch_index = get_mainline_index(patch_commit)
        if patch_index is None:
            return 0, 0, 0
        
        ground_truth_index = get_mainline_index(get_merge_commit(ground_truth))
        if ground_truth_index is None:
            return 0, 0, 0
        
        inducing_index = get_mainline_index(get_merge_commit(inducing_commit))
        if inducing_index is None:
            return 0, 0, 0
        
        num_vulnerable = patch_index - ground_truth_index
        num_identified = patch_index - inducing_index
        
        tp = min(num_vulnerable, num_identified)
        fp = max(0, num_identified - num_vulnerable)
        fn = max(0, num_vulnerable - num_identified)
        
        return tp, fp, fn
    
    def _count_vulnerable_versions(self, patch_commit: str, ground_truth: str) -> int:
        """Count number of vulnerable versions."""
        patch_index = get_mainline_index(patch_commit)
        ground_truth_index = get_mainline_index(get_merge_commit(ground_truth))
        
        if patch_index is None or ground_truth_index is None:
            return 0
        
        return patch_index - ground_truth_index


def evaluate_bisect_accuracy(
    results_path: str,
    ground_truth_path: str,
) -> EvaluationResult:
    """
    Convenience function to evaluate bisect accuracy.
    
    Args:
        results_path: Path to JSON file with bisect results
        ground_truth_path: Path to JSON file with ground truth
        
    Returns:
        EvaluationResult with accuracy metrics
    """
    results = load_json(results_path, {})
    evaluator = Evaluator(ground_truth_path)
    return evaluator.evaluate_commit_accuracy(results)
