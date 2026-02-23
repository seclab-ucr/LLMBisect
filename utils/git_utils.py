"""
Git utilities for interacting with Linux kernel repository.

This module provides functions for:
- Executing git commands
- Parsing commit information
- Tracking file and line changes across commits
"""
import subprocess
import datetime
import os
from typing import List, Dict, Optional, Tuple, Set
from pathlib import Path
from dataclasses import dataclass
from difflib import SequenceMatcher

from ..config import get_config, MAINLINE_TAGS


@dataclass
class CommitInfo:
    """Information about a git commit."""
    hash: str
    version: Tuple[int, int, int, int]
    timestamp: Optional[datetime.datetime] = None
    title: Optional[str] = None


def run_command(cmd: str, cwd: Optional[str] = None) -> List[str]:
    """
    Execute a shell command and return output lines.
    
    Args:
        cmd: Shell command to execute
        cwd: Working directory (defaults to kernel repo)
        
    Returns:
        List of output lines decoded as UTF-8
    """
    if cwd is None:
        cwd = get_config().paths.kernel_repo
        
    full_cmd = f"cd {cwd}; {cmd}" if "cd " not in cmd else cmd
    
    process = subprocess.Popen(
        full_cmd,
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT
    )
    result = process.stdout.readlines()
    return [line.decode("utf-8", errors="ignore") for line in result]


def get_commit_content(commit: str) -> List[str]:
    """
    Get the full diff content of a commit.
    
    Args:
        commit: Commit hash
        
    Returns:
        List of diff lines
    """
    config = get_config()
    lines = run_command(f"git show {commit}", config.paths.kernel_repo)
    
    # Handle merge commits
    if any(line.startswith("Merge") for line in lines):
        for line in lines:
            if line.startswith("Merge"):
                old_commit = line.split(" ")[1]
                break
        lines = run_command(f"git diff {old_commit} {commit}", config.paths.kernel_repo)
    
    return [line.rstrip('\n') for line in lines]


def get_commit_version(commit: str) -> Tuple[int, int, int, int]:
    """
    Extract kernel version from commit's Makefile.
    
    Args:
        commit: Commit hash
        
    Returns:
        Tuple of (version, patchlevel, sublevel, extraversion)
    """
    config = get_config()
    lines = run_command(f"git show {commit}:Makefile", config.paths.kernel_repo)
    
    version = patchlevel = sublevel = 999
    extraversion = 0
    
    for line in lines:
        line = line.strip()
        if line.startswith("VERSION"):
            version = int(line.split("= ")[1])
        elif line.startswith("PATCHLEVEL"):
            patchlevel = int(line.split("= ")[1])
        elif line.startswith("SUBLEVEL"):
            sublevel = int(line.split("= ")[1])
        elif line.startswith("EXTRAVERSION"):
            parts = line.split("= ")
            if len(parts) > 1 and parts[1]:
                ext = parts[1]
                if ext[-1].isdigit():
                    extraversion = int(ext[-1]) - 10
            break
            
    return (version, patchlevel, sublevel, extraversion)


def get_previous_commit(commit: str) -> str:
    """
    Get the parent commit hash.
    
    Args:
        commit: Commit hash
        
    Returns:
        Parent commit hash (first 12 characters)
    """
    config = get_config()
    lines = run_command(f"git show {commit}", config.paths.kernel_repo)
    
    # Check for merge commit
    for line in lines:
        if line.startswith("Merge:"):
            return line.split(" ")[1][:12]
    
    # Regular commit - get from log
    log_lines = run_command(f"git log --pretty=oneline {commit}", config.paths.kernel_repo)
    if len(log_lines) >= 2:
        return log_lines[1][:12]
    
    return ""


def get_commit_timestamp(commit: str) -> Optional[datetime.datetime]:
    """
    Get the commit timestamp.
    
    Args:
        commit: Commit hash
        
    Returns:
        Datetime object or None
    """
    config = get_config()
    lines = run_command(f"git show --pretty=fuller {commit}", config.paths.kernel_repo)
    
    for line in lines:
        if line.startswith("CommitDate"):
            return _parse_commit_date(line)
    return None


def _parse_commit_date(date_line: str) -> Optional[datetime.datetime]:
    """Parse git commit date format."""
    months = {
        "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
        "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12
    }
    
    try:
        parts = date_line.split()
        month = months.get(parts[2])
        if not month:
            return None
        day = int(parts[3])
        time_parts = parts[4].split(":")
        hour, minute, second = int(time_parts[0]), int(time_parts[1]), int(time_parts[2])
        year = int(parts[5])
        return datetime.datetime(year, month, day, hour, minute, second)
    except (IndexError, ValueError):
        return None


def get_commit_title(commit: str) -> str:
    """Get the commit title (first line of message)."""
    config = get_config()
    lines = run_command(f"git log -n 1 --pretty=format:%s {commit}", config.paths.kernel_repo)
    return lines[0].strip() if lines else ""


def get_file_content(commit: str, filepath: str) -> List[str]:
    """
    Get file content at a specific commit.
    
    Args:
        commit: Commit hash
        filepath: Path to file
        
    Returns:
        List of file lines
    """
    config = get_config()
    return run_command(f"git show {commit}:{filepath}", config.paths.kernel_repo)


def file_exists_in_commit(commit: str, filepath: str) -> bool:
    """Check if a file exists in a commit."""
    config = get_config()
    result = run_command(f"git ls-tree -r {commit} -- {filepath}", config.paths.kernel_repo)
    return len(result) > 0


def get_blame_commit(start_commit: str, filepath: str, line_number: int) -> str:
    """
    Get the commit that last modified a specific line.
    
    Args:
        start_commit: Starting commit for blame
        filepath: File path
        line_number: Line number to blame
        
    Returns:
        Commit hash that last modified the line
    """
    config = get_config()
    cmd = f"git blame -L {line_number},{line_number} {start_commit} -- {filepath}"
    result = run_command(cmd, config.paths.kernel_repo)
    
    if result:
        return result[0].split(" ")[0]
    return ""


def get_merge_commit(commit: str) -> str:
    """
    Find the merge commit that brought a commit into mainline.
    
    Args:
        commit: Commit hash
        
    Returns:
        Merge commit hash or original if already on mainline
    """
    config = get_config()
    
    # Check if already on mainline
    mainline_file = Path(config.paths.kernel_repo) / "master_firstparent_commits"
    if mainline_file.exists():
        with open(mainline_file, "r", errors="ignore") as f:
            if any(commit[:12] in line for line in f):
                return commit
    
    result = run_command(f"git find-merge {commit} master", config.paths.kernel_repo)
    return result[0].strip()[:12] if result else commit


def get_corresponding_files(commit1: str, commit2: str) -> Dict[str, Optional[str]]:
    """
    Get file path mappings between two commits (handles renames).
    
    Args:
        commit1: Source commit
        commit2: Target commit
        
    Returns:
        Dictionary mapping source paths to target paths (None if deleted)
    """
    config = get_config()
    cmd = f"git diff -M -l100000 --name-status {commit1} {commit2}"
    result = run_command(cmd, config.paths.kernel_repo)
    
    mapping = {}
    for line in result:
        line = line.strip()
        if "warning" in line or not line:
            continue
            
        parts = line.split("\t")
        if len(parts) < 2:
            continue
            
        change_type = parts[0]
        filepath = parts[1]
        
        if change_type == "D":
            mapping[filepath] = None
        elif change_type == "M":
            mapping[filepath] = filepath
        elif change_type.startswith("R"):
            target_path = parts[2] if len(parts) > 2 else filepath
            mapping[filepath] = target_path
            
    return mapping


def get_fix_tag(commit: str, use_corrections: bool = True) -> Optional[str]:
    """
    Extract the Fixes tag from a commit message.
    
    Args:
        commit: Commit hash
        use_corrections: Whether to apply known corrections
        
    Returns:
        Fix tag commit hash or None
    """
    from ..config import FIX_TAG_CORRECTIONS
    
    if use_corrections and commit[:12] in FIX_TAG_CORRECTIONS:
        return FIX_TAG_CORRECTIONS[commit[:12]]
    
    lines = get_commit_content(commit)
    fix_tags = []
    
    for line in lines:
        line = line.strip()
        if line.startswith("Fixes:"):
            parts = line.split()
            if len(parts) > 1:
                fix_tags.append(parts[1])
    
    if not fix_tags:
        return None
    
    if len(fix_tags) == 1:
        return fix_tags[0]
    
    # Multiple fix tags - return the latest one
    fix_tags.sort(key=lambda x: get_commit_timestamp(x) or datetime.datetime.min)
    return fix_tags[-1]


def generate_target_versions(patch_commit: str) -> List[str]:
    """
    Generate list of kernel versions to check for vulnerability.
    
    Args:
        patch_commit: The patch commit hash
        
    Returns:
        List of version tags between v3.0 and the patch
    """
    version = get_commit_version(patch_commit)
    ref_tag = f"v{version[0]}.{version[1]}"
    
    if ref_tag not in MAINLINE_TAGS:
        return []
    
    end_index = MAINLINE_TAGS.index(ref_tag)
    start_index = MAINLINE_TAGS.index("v3.0")
    
    return MAINLINE_TAGS[start_index:end_index]


def normalize_commit_list(commits: List[str]) -> List[str]:
    """
    Normalize and sort a list of commits by timestamp.
    
    Args:
        commits: List of commit hashes
        
    Returns:
        Sorted, deduplicated list of 12-char commit hashes
    """
    commits = list(set(c[:12] for c in commits))
    commits.sort(key=lambda x: get_commit_timestamp(x) or datetime.datetime.min)
    return commits


def get_mainline_index(commit: str) -> Optional[int]:
    """
    Get the index of a commit's version in the mainline tag list.
    
    Args:
        commit: Commit hash
        
    Returns:
        Index in MAINLINE_TAGS or None
    """
    version = get_commit_version(commit)
    ref_tag = f"v{version[0]}.{version[1]}"
    
    if ref_tag not in MAINLINE_TAGS:
        return None
    
    index = MAINLINE_TAGS.index(ref_tag)
    # If not an RC version, increment to next release
    if version[3] >= 0:  # Not an RC
        index += 1
    return index
