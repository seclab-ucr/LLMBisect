"""
Function parsing utilities for C code analysis.
"""
import re
import logging
from typing import List, Dict, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class FunctionInfo:
    """Information about a function in source code."""
    name: str
    filename: str
    start_line: int
    end_line: int
    content: str = ""
    
    @property
    def line_count(self) -> int:
        return self.end_line - self.start_line + 1


class FunctionParser:
    """Parser for extracting function information from C source files."""
    
    def __init__(self):
        self.func_pattern = re.compile(r"(\*?\w+)\s*\(")
    
    def parse_file(self, filepath: str) -> Dict[str, FunctionInfo]:
        """Parse a C file and extract function information."""
        try:
            with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.read().split("\n")
        except IOError as e:
            logger.error(f"Could not read file {filepath}: {e}")
            return {}
        
        return self._extract_functions(lines, filepath)
    
    def parse_content(self, content: List[str], filename: str = "") -> Dict[str, FunctionInfo]:
        """Parse C source content and extract function information."""
        return self._extract_functions(content, filename)
    
    def _extract_functions(self, lines: List[str], filename: str) -> Dict[str, FunctionInfo]:
        """Extract functions from source lines."""
        functions = {}
        i = 0
        
        while i < len(lines):
            line = lines[i]
            
            if line.strip().startswith("#") or line.strip().startswith("//"):
                i += 1
                continue
            
            func_name = self._detect_function_start(line, lines, i)
            if func_name:
                start_line = i + 1
                end_line = self._find_function_end(lines, i)
                
                if end_line > i:
                    func_content = "\n".join(lines[i:end_line + 1])
                    functions[func_name] = FunctionInfo(
                        name=func_name,
                        filename=filename,
                        start_line=start_line,
                        end_line=end_line + 1,
                        content=func_content,
                    )
                    i = end_line + 1
                    continue
            
            i += 1
        
        return functions
    
    def _detect_function_start(self, line: str, lines: List[str], index: int) -> Optional[str]:
        """Detect if a line starts a function definition."""
        line = line.strip()
        
        if line.endswith(";"):
            return None
        
        match = self.func_pattern.search(line)
        if match:
            func_name = match.group(1)
            if func_name.startswith("*"):
                func_name = func_name[1:]
            
            for j in range(index, min(index + 5, len(lines))):
                if "{" in lines[j]:
                    return func_name
        
        return None
    
    def _find_function_end(self, lines: List[str], start_index: int) -> int:
        """Find the closing brace of a function."""
        brace_count = 0
        found_open = False
        
        for i in range(start_index, len(lines)):
            line = lines[i]
            
            for char in line:
                if char == "{":
                    brace_count += 1
                    found_open = True
                elif char == "}":
                    brace_count -= 1
            
            if found_open and brace_count == 0:
                return i
        
        return start_index


def extract_functions_from_file(filepath: str) -> Dict[str, FunctionInfo]:
    """Extract functions from a file."""
    parser = FunctionParser()
    return parser.parse_file(filepath)


def get_function_at_line(functions: Dict[str, FunctionInfo], line_number: int) -> Optional[FunctionInfo]:
    """Find which function contains a given line number."""
    for func_info in functions.values():
        if func_info.start_line <= line_number <= func_info.end_line:
            return func_info
    return None
