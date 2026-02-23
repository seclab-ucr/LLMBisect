"""
Critical lines analysis for vulnerability patches.

Identifies the most important lines in a patch that are related to
the vulnerability being fixed.
"""
import logging
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field

from ..config import get_config
from ..utils.git_utils import get_commit_content, get_previous_commit, get_file_content
from ..utils.patch_parser import parse_deleted_lines, filter_meaningful_deleted_lines
from ..utils.file_utils import save_json, ensure_dir
from ..llm import identify_critical_lines

logger = logging.getLogger(__name__)


@dataclass
class CriticalLine:
    """A critical line in a vulnerability patch."""
    filename: str
    function_name: str
    line_number: int  # Line number within the function
    absolute_line: int  # Absolute line number in file
    content: str


@dataclass
class CriticalLinesResult:
    """Result of critical lines analysis."""
    patch_commit: str
    lines: List[CriticalLine] = field(default_factory=list)
    functions: Dict[str, Dict] = field(default_factory=dict)
    
    @property
    def has_deleted_lines(self) -> bool:
        return len(self.lines) > 0


class CriticalLinesAnalyzer:
    """
    Analyzes patches to identify critical lines related to vulnerabilities.
    """
    
    def __init__(self):
        self.config = get_config()
    
    def analyze(self, patch_commit: str, use_llm: bool = True) -> CriticalLinesResult:
        """
        Analyze a patch to identify critical lines.
        
        Args:
            patch_commit: The fix patch commit hash
            use_llm: Whether to use LLM for filtering/identifying critical lines
            
        Returns:
            CriticalLinesResult with identified critical lines
        """
        result = CriticalLinesResult(patch_commit=patch_commit)
        
        # Get patch content
        patch_content = get_commit_content(patch_commit)
        prev_commit = get_previous_commit(patch_commit)
        
        # Check if patch has meaningful deleted lines
        meaningful_deleted = filter_meaningful_deleted_lines(patch_content)
        
        if meaningful_deleted:
            # Analyze deleted lines
            result = self._analyze_deleted_lines(
                patch_commit, prev_commit, patch_content, use_llm
            )
        else:
            # Analyze added-only patches
            result = self._analyze_added_lines(patch_commit, prev_commit, use_llm)
        
        # Store results
        self._store_results(patch_commit, result)
        
        return result
    
    def _analyze_deleted_lines(
        self,
        patch_commit: str,
        prev_commit: str,
        patch_content: List[str],
        use_llm: bool,
    ) -> CriticalLinesResult:
        """Analyze patches with deleted lines."""
        result = CriticalLinesResult(patch_commit=patch_commit)
        
        # Get all deleted lines
        deleted_lines = parse_deleted_lines(patch_content)
        
        # Use LLM to identify critical lines if enabled
        if use_llm and sum(len(lines) for lines in deleted_lines.values()) > 1:
            llm_critical = identify_critical_lines(patch_commit)
            filtered_lines = self._filter_with_llm_results(
                deleted_lines, llm_critical, prev_commit
            )
        else:
            filtered_lines = deleted_lines
        
        # Convert to CriticalLine objects
        for filename, line_numbers in filtered_lines.items():
            file_content = get_file_content(prev_commit, filename)
            
            for line_num in line_numbers:
                if line_num <= len(file_content):
                    content = file_content[line_num - 1].strip()
                    
                    critical_line = CriticalLine(
                        filename=filename,
                        function_name="",  # Would need function parsing
                        line_number=line_num,
                        absolute_line=line_num,
                        content=content,
                    )
                    result.lines.append(critical_line)
        
        return result
    
    def _analyze_added_lines(
        self,
        patch_commit: str,
        prev_commit: str,
        use_llm: bool,
    ) -> CriticalLinesResult:
        """Analyze patches that only add lines (no deletions)."""
        result = CriticalLinesResult(patch_commit=patch_commit)
        
        if not use_llm:
            return result
        
        # For add-only patches, use LLM to identify related lines
        # in the pre-patch version that have data dependencies
        llm_critical = identify_critical_lines(patch_commit, for_added_only=True)
        
        for filename, func_name, line_num, content in llm_critical:
            critical_line = CriticalLine(
                filename=filename,
                function_name=func_name,
                line_number=line_num,
                absolute_line=line_num,  # Approximate
                content=content,
            )
            result.lines.append(critical_line)
        
        return result
    
    def _filter_with_llm_results(
        self,
        deleted_lines: Dict[str, set],
        llm_critical: List[Tuple],
        prev_commit: str,
    ) -> Dict[str, set]:
        """Filter deleted lines based on LLM identification."""
        filtered = {}
        
        # Extract critical line content from LLM results
        critical_content = set()
        for element in llm_critical:
            if len(element) >= 4:
                content = element[3].replace(";", "").strip()
                if content:
                    critical_content.add(content)
        
        # Filter deleted lines
        for filename, line_numbers in deleted_lines.items():
            file_content = get_file_content(prev_commit, filename)
            filtered_nums = set()
            
            for line_num in line_numbers:
                if line_num <= len(file_content):
                    content = file_content[line_num - 1].strip()
                    # Keep if content matches any critical line
                    if any(content in crit for crit in critical_content):
                        filtered_nums.add(line_num)
            
            if filtered_nums:
                filtered[filename] = filtered_nums
        
        return filtered
    
    def _store_results(self, patch_commit: str, result: CriticalLinesResult) -> None:
        """Store analysis results to disk."""
        config = get_config()
        output_dir = f"{config.paths.store_path}{patch_commit}/vul_version"
        ensure_dir(output_dir)
        
        # Store critical lines
        lines_data = [
            (l.filename, l.function_name, l.absolute_line)
            for l in result.lines
        ]
        save_json(lines_data, f"{output_dir}/ref_file_func_critical_lines.json")


def extract_critical_lines(
    patch_commit: str,
    use_llm: bool = True,
) -> List[CriticalLine]:
    """
    Convenience function to extract critical lines from a patch.
    
    Args:
        patch_commit: The fix patch commit hash
        use_llm: Whether to use LLM for analysis
        
    Returns:
        List of CriticalLine objects
    """
    analyzer = CriticalLinesAnalyzer()
    result = analyzer.analyze(patch_commit, use_llm)
    return result.lines
