"""
Patch parsing utilities.

This module provides functions for parsing git diff output to extract
changed lines, functions, and file information.
"""
from typing import List, Dict, Set, Tuple, Optional
from dataclasses import dataclass, field


@dataclass
class PatchInfo:
    """Parsed patch information."""
    files: List[str] = field(default_factory=list)
    deleted_lines: Dict[str, Set[int]] = field(default_factory=dict)
    added_lines: Dict[str, Set[int]] = field(default_factory=dict)
    functions: Dict[str, Set[str]] = field(default_factory=dict)


def parse_deleted_lines(diff_lines: List[str]) -> Dict[str, Set[int]]:
    """
    Extract deleted line numbers from diff output.
    
    Args:
        diff_lines: Lines of git diff output
        
    Returns:
        Dictionary mapping file paths to sets of deleted line numbers
    """
    deleted_lines = {}
    diff_sections = _split_diff_sections(diff_lines)
    
    for start, end in diff_sections:
        _parse_deleted_section(deleted_lines, start, end, diff_lines)
    
    return deleted_lines


def parse_added_lines(diff_lines: List[str]) -> Dict[str, Set[int]]:
    """
    Extract added line numbers from diff output.
    
    Args:
        diff_lines: Lines of git diff output
        
    Returns:
        Dictionary mapping file paths to sets of added line numbers
    """
    added_lines = {}
    diff_sections = _split_diff_sections(diff_lines)
    
    for start, end in diff_sections:
        _parse_added_section(added_lines, start, end, diff_lines)
    
    return added_lines


def get_changed_functions(diff_lines: List[str]) -> Dict[str, Set[str]]:
    """
    Extract function names from @@ headers in diff.
    
    This is a simple heuristic - extracts function names from the 
    context shown in diff hunk headers.
    
    Args:
        diff_lines: Lines of git diff output
        
    Returns:
        Dictionary mapping file paths to sets of function names
    """
    functions = {}
    current_file = None
    
    for line in diff_lines:
        if line.startswith("diff --git"):
            # Extract file path
            parts = line.split(" b/")
            if len(parts) > 1:
                current_file = parts[1].strip()
                if current_file not in functions:
                    functions[current_file] = set()
        elif line.startswith("@@") and current_file:
            # Extract function name from hunk header
            func_name = _extract_function_from_hunk(line)
            if func_name:
                functions[current_file].add(func_name)
    
    return functions


def _split_diff_sections(diff_lines: List[str]) -> List[Tuple[int, int]]:
    """Split diff into sections per file."""
    indices = [i for i, line in enumerate(diff_lines) if line.startswith("diff")]
    indices.append(len(diff_lines))
    
    sections = []
    for i in range(len(indices) - 1):
        sections.append((indices[i], indices[i + 1]))
    
    return sections


def _parse_deleted_section(
    deleted_lines: Dict[str, Set[int]],
    start: int,
    end: int,
    diff_lines: List[str]
) -> None:
    """Parse deleted lines from a diff section."""
    filename = _extract_old_filename(diff_lines[start:end])
    if not filename:
        return
    
    deleted_lines[filename] = set()
    line_number = 0
    tracking = False
    
    for line in diff_lines[start:end]:
        if line.startswith("@@"):
            tracking = True
            try:
                # Extract starting line number: @@ -START,COUNT +...
                line_number = int(line.split("-")[1].split(",")[0]) - 1
            except (IndexError, ValueError):
                tracking = False
                continue
        elif line.startswith("+"):
            continue  # Skip added lines
        else:
            if tracking:
                line_number += 1
                if line.startswith("-"):
                    deleted_lines[filename].add(line_number)
    
    if not deleted_lines[filename]:
        del deleted_lines[filename]


def _parse_added_section(
    added_lines: Dict[str, Set[int]],
    start: int,
    end: int,
    diff_lines: List[str]
) -> None:
    """Parse added lines from a diff section."""
    filename = _extract_new_filename(diff_lines[start:end])
    if not filename:
        return
    
    added_lines[filename] = set()
    line_number = 0
    tracking = False
    
    for line in diff_lines[start:end]:
        if line.startswith("@@"):
            tracking = True
            try:
                line_number = int(line.split("-")[1].split(",")[0]) - 1
            except (IndexError, ValueError):
                tracking = False
                continue
        elif line.startswith("+"):
            if tracking:
                added_lines[filename].add(line_number + 1)
        else:
            if tracking:
                line_number += 1
    
    if not added_lines[filename]:
        del added_lines[filename]


def _extract_old_filename(section: List[str]) -> Optional[str]:
    """Extract the old filename from a diff section."""
    for line in section:
        if line.startswith("---"):
            return line[6:].strip()  # Skip "--- a/"
        elif line.startswith("rename from"):
            return line[12:].strip()
    return None


def _extract_new_filename(section: List[str]) -> Optional[str]:
    """Extract the new filename from a diff section."""
    for line in section:
        if line.startswith("+++"):
            path = line[6:].strip()  # Skip "+++ b/"
            return path if path != "/dev/null" else None
        elif line.startswith("rename to"):
            return line[10:].strip()
    return None


def _extract_function_from_hunk(hunk_header: str) -> Optional[str]:
    """Extract function name from diff hunk header."""
    # Hunk format: @@ -start,count +start,count @@ function_context
    if "(" not in hunk_header:
        return None
    
    try:
        # Get the context part after @@
        context = hunk_header.split("@@")[-1].strip()
        if not context:
            return None
        
        # Extract function name (text before the first '(')
        func_part = context.split("(")[0]
        # Get the last word (the function name)
        parts = func_part.split()
        if parts:
            func_name = parts[-1]
            # Remove pointer prefix if present
            if func_name.startswith("*"):
                func_name = func_name[1:]
            return func_name if func_name else None
    except (IndexError, ValueError):
        return None
    
    return None


def filter_meaningful_deleted_lines(diff_lines: List[str]) -> List[str]:
    """
    Filter out non-meaningful deleted lines (comments, empty, etc.).
    
    Args:
        diff_lines: Lines of diff output
        
    Returns:
        List of meaningful deleted lines
    """
    meaningful = []
    
    for line in diff_lines:
        if not line.startswith("-") or line.startswith("---"):
            continue
        
        content = line[1:].strip()
        
        # Skip empty lines
        if not content:
            continue
        
        # Skip comment-only lines
        if content.startswith("//") or content.startswith("/*") or content.startswith("*"):
            continue
        
        # Skip trace/debug lines
        if "TRACE(" in content or "DEBUG(" in content:
            continue
        
        meaningful.append(line)
    
    return meaningful


def get_patch_content_string(
    diff_lines: List[str],
    strip_fixes: bool = False,
    strip_message: bool = False
) -> str:
    """
    Convert diff lines to a string, with optional filtering.
    
    Args:
        diff_lines: Lines of diff output
        strip_fixes: Remove "Fixes:" lines
        strip_message: Remove commit message (keep only diff)
        
    Returns:
        Filtered diff as string
    """
    lines = diff_lines
    
    if strip_fixes:
        lines = [l for l in lines if "Fixes:" not in l]
    
    if strip_message:
        for i, line in enumerate(lines):
            if line.startswith("diff"):
                lines = lines[i:]
                break
    
    return "\n".join(lines)
