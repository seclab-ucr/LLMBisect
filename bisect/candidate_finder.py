"""
Candidate commit finder for vulnerability bisection.

This module provides methods to find candidate commits that may have
introduced a vulnerability:
1. Function-based: Find all commits that modified the affected functions
2. Critical-line-based: Trace back through git blame for critical lines
"""
import logging
from typing import List, Set, Dict, Optional, Tuple
from dataclasses import dataclass, field
from multiprocessing import Pool

from ..config import get_config, BisectConfig
from ..utils.git_utils import (
    get_commit_content,
    get_previous_commit,
    get_blame_commit,
    get_commit_timestamp,
    normalize_commit_list,
    file_exists_in_commit,
    get_corresponding_files,
    run_command,
)
from ..utils.patch_parser import parse_deleted_lines, get_changed_functions

logger = logging.getLogger(__name__)


@dataclass
class CandidateFinder:
    """
    Finds candidate commits that may have introduced a vulnerability.
    """
    config: BisectConfig = field(default_factory=lambda: get_config().bisect)
    
    def find_all_candidates(self, patch_commit: str) -> Dict[str, List[str]]:
        """
        Find all candidate commits using multiple strategies.
        
        Args:
            patch_commit: The fix patch commit hash
            
        Returns:
            Dictionary with keys 'function', 'critical', 'all' containing candidate lists
        """
        results = {
            'function': [],
            'critical': [],
            'all': []
        }
        
        # Get function-based candidates
        function_candidates = find_function_candidates(patch_commit)
        results['function'] = function_candidates
        
        # Get critical-line candidates
        critical_candidates = find_critical_line_candidates(patch_commit)
        results['critical'] = critical_candidates
        
        # Combine all unique candidates
        all_candidates = list(set(function_candidates + critical_candidates))
        results['all'] = normalize_commit_list(all_candidates)
        
        return results


def find_function_candidates(patch_commit: str) -> List[str]:
    """
    Find commits that modified the same functions as the patch.
    
    Uses `git log -L :function:file` to find all commits that touched
    the affected functions.
    
    Args:
        patch_commit: The fix patch commit hash
        
    Returns:
        List of candidate commit hashes, sorted by timestamp
    """
    config = get_config()
    prev_commit = get_previous_commit(patch_commit)
    
    # Get functions changed by the patch
    patch_content = get_commit_content(patch_commit)
    changed_functions = get_changed_functions(patch_content)
    
    logger.debug(f"Changed functions in {patch_commit}: {changed_functions}")
    
    all_candidates = []
    
    for filename, funcnames in changed_functions.items():
        for funcname in funcnames:
            candidates = _get_function_history(prev_commit, filename, funcname)
            all_candidates.extend(candidates)
    
    return normalize_commit_list(all_candidates)


def find_critical_line_candidates(
    patch_commit: str,
    critical_lines: Optional[List[Tuple[str, int]]] = None,
) -> List[str]:
    """
    Find candidates by tracing critical lines through git blame.
    
    For each critical line, traces back through git history to find
    all commits that touched that line.
    
    Args:
        patch_commit: The fix patch commit hash
        critical_lines: Optional list of (filename, line_number) tuples.
                       If not provided, uses deleted lines from patch.
        
    Returns:
        List of candidate commit hashes, sorted by timestamp
    """
    config = get_config()
    prev_commit = get_previous_commit(patch_commit)
    
    # Get critical lines if not provided
    if critical_lines is None:
        patch_content = get_commit_content(patch_commit)
        deleted_lines = parse_deleted_lines(patch_content)
        critical_lines = [
            (filename, line_num)
            for filename, lines in deleted_lines.items()
            for line_num in lines
        ]
    
    logger.debug(f"Tracing {len(critical_lines)} critical lines")
    
    all_candidates = set()
    
    # Trace each line back through history
    if config.bisect.enable_parallel and len(critical_lines) > 1:
        with Pool(config.bisect.pool_size) as p:
            args = [(patch_commit, fn, ln) for fn, ln in critical_lines]
            results = p.map(_trace_line_wrapper, args)
            for candidates in results:
                all_candidates.update(candidates)
    else:
        for filename, line_number in critical_lines:
            candidates = _trace_line_history(patch_commit, filename, line_number)
            all_candidates.update(candidates)
    
    return normalize_commit_list(list(all_candidates))


def _get_function_history(commit: str, filename: str, funcname: str) -> List[str]:
    """Get all commits that modified a specific function."""
    config = get_config()
    
    cmd = f"git log {commit} -L :{funcname}:{filename}"
    lines = run_command(cmd, config.paths.kernel_repo)
    
    commits = []
    for line in lines:
        if line.startswith("commit"):
            commit_hash = line.split()[1].strip()
            commits.append(commit_hash)
    
    return commits


def _trace_line_wrapper(args: tuple) -> Set[str]:
    """Wrapper for multiprocessing."""
    return _trace_line_history(*args)


def _trace_line_history(
    patch_commit: str,
    filename: str,
    line_number: int,
) -> Set[str]:
    """
    Trace a line back through git history using blame.
    
    Args:
        patch_commit: Starting patch commit
        filename: File containing the line
        line_number: Line number to trace
        
    Returns:
        Set of commit hashes that touched this line
    """
    config = get_config()
    candidates = set()
    
    vul_commit = get_previous_commit(patch_commit)
    current_commit = vul_commit
    current_file = filename
    current_line = line_number
    
    while current_line is not None:
        # Get blame for current line
        blame_commit = get_blame_commit(current_commit, current_file, current_line)
        
        if not blame_commit:
            break
        
        # Check for initial commit
        if blame_commit.startswith("^") or blame_commit == config.bisect.initial_commit:
            candidates.add(config.bisect.initial_commit)
            break
        
        candidates.add(blame_commit[:12])
        
        # Move to previous commit
        prev_commit = get_previous_commit(blame_commit)
        if not prev_commit:
            break
        
        # Get corresponding file/line in previous commit
        current_file, current_line = _get_corresponding_line(
            current_commit, prev_commit, current_file, current_line
        )
        current_commit = prev_commit
    
    return candidates


def _get_corresponding_line(
    commit1: str,
    commit2: str,
    filename: str,
    line_number: int,
) -> Tuple[Optional[str], Optional[int]]:
    """
    Find the corresponding line in a different commit.
    
    Handles file renames and line number changes.
    
    Args:
        commit1: Source commit
        commit2: Target commit
        filename: Source filename
        line_number: Source line number
        
    Returns:
        Tuple of (target_filename, target_line_number), either may be None
    """
    # Check if file exists in target commit
    if file_exists_in_commit(commit2, filename):
        target_file = filename
    else:
        # Try to find renamed file
        file_mapping = get_corresponding_files(commit1, commit2)
        target_file = file_mapping.get(filename)
        if target_file is None:
            return None, None
    
    # For simplicity, assume same line number if file exists
    # A more accurate implementation would diff the files and map lines
    return target_file, line_number
