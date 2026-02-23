"""
Main bisector logic for finding bug-inducing commits.

This module orchestrates the bisection process:
1. Find candidate commits using multiple strategies
2. Filter candidates using LLM to check if they introduce the vulnerability
3. Select the final bug-inducing commit from filtered candidates
"""
import logging
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from multiprocessing import Pool

from ..config import get_config, BisectConfig
from ..llm import (
    determine_if_commit_introduces_vulnerability,
    determine_which_commit_introduces_vulnerability,
)
from ..utils.git_utils import normalize_commit_list, get_commit_timestamp
from .candidate_finder import CandidateFinder

logger = logging.getLogger(__name__)


@dataclass
class BisectResult:
    """Result of vulnerability bisection."""
    patch_commit: str
    inducing_commit: Optional[str] = None
    candidates_checked: int = 0
    candidates_filtered: List[str] = field(default_factory=list)
    all_candidates: Dict[str, List[str]] = field(default_factory=dict)
    confidence: float = 0.0
    error: Optional[str] = None
    
    @property
    def success(self) -> bool:
        return self.inducing_commit is not None and self.error is None


@dataclass
class Bisector:
    """
    Main class for finding bug-inducing commits.
    
    Uses a multi-strategy approach:
    1. Collect candidates from function history and line blame
    2. Filter candidates using LLM to identify those that may introduce vulnerability
    3. Use LLM to select the most likely bug-inducing commit
    """
    config: BisectConfig = field(default_factory=lambda: get_config().bisect)
    candidate_finder: CandidateFinder = field(default_factory=CandidateFinder)
    
    def bisect(self, patch_commit: str) -> BisectResult:
        """
        Find the bug-inducing commit for a vulnerability fix.
        
        Args:
            patch_commit: The fix patch commit hash
            
        Returns:
            BisectResult with the identified inducing commit
        """
        result = BisectResult(patch_commit=patch_commit)
        
        try:
            # Step 1: Find all candidate commits
            logger.info(f"Finding candidates for {patch_commit}")
            candidates = self.candidate_finder.find_all_candidates(patch_commit)
            result.all_candidates = candidates
            
            all_candidates = candidates['all']
            logger.info(f"Found {len(all_candidates)} total candidates")
            
            if not all_candidates:
                result.error = "No candidates found"
                return result
            
            # Step 2: Filter candidates using LLM
            logger.info("Filtering candidates with LLM")
            filtered = self._filter_candidates(patch_commit, all_candidates)
            result.candidates_filtered = filtered
            result.candidates_checked = len(all_candidates)
            
            if not filtered:
                result.error = "No candidates passed LLM filter"
                return result
            
            # Step 3: Select final bug-inducing commit
            logger.info(f"Selecting from {len(filtered)} filtered candidates")
            inducing_commit = self._select_inducing_commit(patch_commit, filtered)
            result.inducing_commit = inducing_commit
            
            if inducing_commit:
                result.confidence = 1.0 / len(filtered)  # Simple confidence
            
        except Exception as e:
            logger.exception(f"Bisect failed for {patch_commit}")
            result.error = str(e)
        
        return result
    
    def _filter_candidates(
        self,
        patch_commit: str,
        candidates: List[str],
    ) -> List[str]:
        """
        Filter candidates using LLM to check if they introduce vulnerability.
        
        Args:
            patch_commit: The fix patch commit
            candidates: List of candidate commits to check
            
        Returns:
            List of candidates that may introduce the vulnerability
        """
        filtered = []
        
        if self.config.enable_parallel and len(candidates) > 1:
            # Parallel filtering
            args = [(patch_commit, c) for c in candidates]
            with Pool(self.config.pool_size) as p:
                results = p.map(_check_candidate_wrapper, args)
            
            for candidate, introduces in zip(candidates, results):
                if introduces:
                    filtered.append(candidate)
        else:
            # Sequential filtering
            for candidate in candidates:
                if determine_if_commit_introduces_vulnerability(patch_commit, candidate):
                    filtered.append(candidate)
        
        return normalize_commit_list(filtered)
    
    def _select_inducing_commit(
        self,
        patch_commit: str,
        candidates: List[str],
    ) -> Optional[str]:
        """
        Select the most likely bug-inducing commit from candidates.
        
        Args:
            patch_commit: The fix patch commit
            candidates: Filtered candidate commits
            
        Returns:
            The selected bug-inducing commit hash
        """
        if not candidates:
            return None
        
        if len(candidates) == 1:
            return candidates[0]
        
        # Use LLM to select from candidates
        return determine_which_commit_introduces_vulnerability(patch_commit, candidates)


def _check_candidate_wrapper(args: tuple) -> bool:
    """Wrapper for multiprocessing."""
    patch_commit, candidate = args
    return determine_if_commit_introduces_vulnerability(patch_commit, candidate)


def bisect_vulnerability(
    patch_commit: str,
    config: Optional[BisectConfig] = None,
) -> BisectResult:
    """
    Convenience function to bisect a vulnerability.
    
    Args:
        patch_commit: The fix patch commit hash
        config: Optional bisect configuration
        
    Returns:
        BisectResult with the identified inducing commit
    """
    bisector = Bisector(config=config or get_config().bisect)
    return bisector.bisect(patch_commit)


def bisect_multiple(
    patch_commits: List[str],
    parallel: bool = False,
) -> Dict[str, BisectResult]:
    """
    Bisect multiple vulnerability patches.
    
    Args:
        patch_commits: List of fix patch commits
        parallel: Whether to process in parallel (not recommended due to LLM rate limits)
        
    Returns:
        Dictionary mapping patch commits to their results
    """
    results = {}
    
    for patch_commit in patch_commits:
        logger.info(f"Processing {patch_commit}")
        results[patch_commit] = bisect_vulnerability(patch_commit)
    
    return results
