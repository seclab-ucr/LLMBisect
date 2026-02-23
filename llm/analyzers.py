"""
High-level LLM analysis functions for vulnerability detection.
"""
import re
import logging
from typing import List, Optional, Tuple

from .client import get_client, LLMResponse
from .prompts import PromptBuilder
from ..config import get_config
from ..utils.git_utils import get_commit_content, get_previous_commit
from ..utils.patch_parser import get_patch_content_string, filter_meaningful_deleted_lines

logger = logging.getLogger(__name__)


def determine_if_commit_introduces_vulnerability(
    patch_commit: str,
    suspect_commit: str,
    strip_fixes: bool = True,
) -> bool:
    """
    Determine if a specific commit introduced the vulnerability that the patch fixes.
    
    Args:
        patch_commit: The fix patch commit hash
        suspect_commit: The commit to check
        strip_fixes: Whether to remove Fixes: lines from patch content
        
    Returns:
        True if the commit likely introduced the vulnerability
    """
    client = get_client()
    config = get_config()
    
    # Get patch content
    patch_lines = get_commit_content(patch_commit)
    patch_content = get_patch_content_string(patch_lines, strip_fixes=strip_fixes)
    
    # Get suspect commit content
    commit_lines = get_commit_content(suspect_commit)
    commit_content = get_patch_content_string(commit_lines)
    
    # Check if content is too long
    if len(commit_content) // 4 > config.llm.max_context_tokens:
        logger.warning(f"Commit {suspect_commit} content too long, assuming True")
        return True
    
    # Build and send prompt
    messages = PromptBuilder.build_commit_check_prompt(patch_content, commit_content)
    response = client.chat(messages)
    
    if not response.success:
        logger.error(f"LLM request failed: {response.error}")
        return True  # Assume true on error to be conservative
    
    logger.debug(f"LLM response for {suspect_commit}: {response.content}")
    
    # Parse response
    result = _parse_boolean_response(response.content)
    logger.info(f"Commit {suspect_commit} introduces vulnerability: {result}")
    
    return result


def determine_which_commit_introduces_vulnerability(
    patch_commit: str,
    candidate_commits: List[str],
) -> Optional[str]:
    """
    From a list of candidate commits, determine which one introduced the vulnerability.
    
    Args:
        patch_commit: The fix patch commit hash
        candidate_commits: List of candidate commit hashes
        
    Returns:
        The commit hash that most likely introduced the vulnerability, or None
    """
    if not candidate_commits:
        return None
    
    if len(candidate_commits) == 1:
        return candidate_commits[0]
    
    client = get_client()
    config = get_config()
    
    # Get patch content
    patch_lines = get_commit_content(patch_commit)
    patch_content = get_patch_content_string(patch_lines, strip_fixes=True)
    
    # Gather commit contents, respecting token limits
    commits_content = []
    total_tokens = 0
    
    for commit in candidate_commits:
        commit_lines = get_commit_content(commit)
        content = get_patch_content_string(commit_lines)
        content_tokens = len(content) // 4  # Rough estimate
        
        # Skip very large commits unless it's the only candidate
        if content_tokens > config.llm.max_context_tokens and len(candidate_commits) > 1:
            logger.warning(f"Skipping large commit {commit} ({content_tokens} tokens)")
            continue
        
        # Check if we need to make intermediate decision
        if total_tokens + content_tokens > config.llm.max_context_tokens and commits_content:
            # Make intermediate decision with current commits
            intermediate_result = _query_which_commit(
                client, patch_content, commits_content
            )
            if intermediate_result:
                commits_content = [(intermediate_result, get_patch_content_string(
                    get_commit_content(intermediate_result)
                ))]
                total_tokens = len(commits_content[0][1]) // 4
        
        commits_content.append((commit, content))
        total_tokens += content_tokens
    
    if not commits_content:
        return candidate_commits[-1] if candidate_commits else None
    
    # Final query
    return _query_which_commit(client, patch_content, commits_content)


def identify_critical_lines(
    patch_commit: str,
    for_added_only: bool = False,
    function_content: Optional[str] = None,
) -> List[Tuple[str, str, int, str]]:
    """
    Identify the critical lines in a patch that are related to the vulnerability.
    
    Args:
        patch_commit: The fix patch commit hash
        for_added_only: Whether the patch only adds code (no deletions)
        function_content: Function definitions for context (required if for_added_only)
        
    Returns:
        List of (filename, function_name, line_number, line_content) tuples
    """
    client = get_client()
    
    # Get patch content
    patch_lines = get_commit_content(patch_commit)
    patch_content = get_patch_content_string(patch_lines)
    
    # Calculate number of lines to identify
    meaningful_deleted = filter_meaningful_deleted_lines(patch_lines)
    num_lines = max(1, len(meaningful_deleted) // 3 + 1)
    
    # Build appropriate prompt
    if for_added_only and function_content:
        messages = PromptBuilder.build_critical_lines_add_prompt(
            patch_content, function_content, num_lines
        )
    else:
        messages = PromptBuilder.build_critical_lines_prompt(patch_content, num_lines)
    
    # First request
    response = client.chat(messages)
    if not response.success:
        logger.error(f"Failed to identify critical lines: {response.error}")
        return []
    
    # Add assistant response and format request
    messages.append({"role": "assistant", "content": response.content})
    messages.append({"role": "user", "content": PromptBuilder.build_critical_lines_format_prompt()})
    
    # Second request for formatted output
    response = client.chat(messages)
    if not response.success:
        logger.error(f"Failed to format critical lines: {response.error}")
        return []
    
    return _parse_critical_lines_response(response.content)


def _parse_boolean_response(response: str) -> bool:
    """Parse True/False from LLM response."""
    if "True" in response and "False" not in response:
        return True
    elif "False" in response and "True" not in response:
        return False
    else:
        # Ambiguous response, assume True to be conservative
        logger.warning("Ambiguous LLM response, assuming True")
        return True


def _query_which_commit(
    client,
    patch_content: str,
    commits_content: List[tuple],
) -> Optional[str]:
    """Query LLM to determine which commit introduced vulnerability."""
    if not commits_content:
        return None
    
    messages = PromptBuilder.build_which_commit_prompt(patch_content, commits_content)
    response = client.chat(messages)
    
    if not response.success:
        logger.error(f"Which-commit query failed: {response.error}")
        return None
    
    # Parse the last line for commit hash
    result = response.content.strip().split("\n")[-1]
    result = result.replace("*", "").replace("`", "").replace("Commit", "")
    
    if ":" in result:
        result = result.split(":")[-1]
    
    result = result.strip()[:12]
    
    # Validate it looks like a commit hash
    if re.fullmatch(r"[0-9a-f]+", result):
        return result
    
    logger.warning(f"Could not parse commit from response: {result}")
    return None


def _parse_critical_lines_response(response: str) -> List[Tuple[str, str, int, str]]:
    """Parse critical lines from LLM response."""
    elements = []
    
    for line in response.split("\n"):
        line = line.strip()
        if not line:
            continue
        
        # Remove list brackets
        if line.endswith("]"):
            line = line[:-1]
        if line.startswith("["):
            line = line[1:]
        
        # Parse tuple
        if line.startswith("(") and ")" in line:
            if line.endswith(","):
                line = line[:-1]
            try:
                element = eval(line)
                if len(element) == 4:
                    elements.append(element)
            except (SyntaxError, ValueError) as e:
                logger.debug(f"Could not parse line: {line}, error: {e}")
                continue
    
    return elements
