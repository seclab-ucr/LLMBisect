"""
Utility modules for LLM-Bisect.
"""
from .git_utils import (
    run_command,
    get_commit_content,
    get_commit_version,
    get_previous_commit,
    get_commit_timestamp,
    get_commit_title,
    get_file_content,
    file_exists_in_commit,
    get_blame_commit,
    get_merge_commit,
    get_corresponding_files,
    get_fix_tag,
    generate_target_versions,
    normalize_commit_list,
    get_mainline_index,
    CommitInfo,
)
from .patch_parser import (
    parse_deleted_lines,
    parse_added_lines,
    get_changed_functions,
    PatchInfo,
)
from .file_utils import (
    save_json,
    load_json,
    ensure_dir,
    store_file_content,
)

__all__ = [
    # Git utilities
    "run_command",
    "get_commit_content", 
    "get_commit_version",
    "get_previous_commit",
    "get_commit_timestamp",
    "get_commit_title",
    "get_file_content",
    "file_exists_in_commit",
    "get_blame_commit",
    "get_merge_commit",
    "get_corresponding_files",
    "get_fix_tag",
    "generate_target_versions",
    "normalize_commit_list",
    "get_mainline_index",
    "CommitInfo",
    # Patch parsing
    "parse_deleted_lines",
    "parse_added_lines",
    "get_changed_functions",
    "PatchInfo",
    # File utilities
    "save_json",
    "load_json",
    "ensure_dir",
    "store_file_content",
]
