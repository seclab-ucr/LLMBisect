"""
Prompt templates for LLM vulnerability analysis.
"""
from typing import List, Dict, Optional
from dataclasses import dataclass


@dataclass
class PromptBuilder:
    """Builder for constructing LLM prompts for vulnerability analysis."""
    
    @staticmethod
    def build_critical_lines_prompt(patch_content: str, num_lines: int) -> List[Dict[str, str]]:
        """
        Build prompt for identifying critical deleted lines in a patch.
        
        Args:
            patch_content: The patch diff content
            num_lines: Number of critical lines to identify
            
        Returns:
            List of messages for the conversation
        """
        messages = []
        
        user_msg = (
            "You are an experienced Linux program analysis expert. "
            "I am working on analyzing the Linux kernel patches that fix vulnerabilities. "
            "I will give you the content of the patch. You should return the most important "
            "and representative lines which are deleted in the patch. The patch is:\n\n"
            f"{patch_content}\n\n"
            f"Considering the purpose of the patch, from the lines which are deleted in the patch, "
            f"pick the {num_lines} important and representative lines which are closely related "
            "to the logic of the vulnerability."
        )
        messages.append({"role": "user", "content": user_msg})
        
        return messages
    
    @staticmethod
    def build_critical_lines_format_prompt() -> str:
        """Build follow-up prompt to format critical lines output."""
        return (
            "Output the above most important and representative lines in the format of a "
            "python list [], each element in the list is a tuple "
            "(filename, functionname, linenum, line), the linenum is the line number inside "
            "the corresponding function. Each element is printed in one line."
        )
    
    @staticmethod
    def build_critical_lines_add_prompt(
        patch_content: str,
        function_content: str,
        num_lines: int
    ) -> List[Dict[str, str]]:
        """
        Build prompt for identifying critical lines when patch only adds code.
        
        Args:
            patch_content: The patch diff content
            function_content: Complete function definitions before the patch
            num_lines: Number of critical lines to identify
            
        Returns:
            List of messages for the conversation
        """
        messages = []
        
        user_msg = (
            "You are an experienced Linux program analysis expert. "
            "I am working on analyzing the Linux kernel patches that fix vulnerabilities. "
            "I will give you the content of the patch and the content of complete functions "
            "before the patch. You should return the most important and representative lines "
            "before the patch is applied. The patch is:\n\n"
            f"{patch_content}\n\n"
            f"The complete functions before the patch are:\n{function_content}\n\n"
            "Considering the purpose of the patch, list important and representative lines "
            "with the corresponding functions before the patch is applied. "
            "These lines must have data dependency with the added lines in the patch."
        )
        messages.append({"role": "user", "content": user_msg})
        
        return messages
    
    @staticmethod
    def build_commit_check_prompt(
        patch_content: str,
        commit_content: str
    ) -> List[Dict[str, str]]:
        """
        Build prompt to check if a commit introduces a vulnerability.
        
        Args:
            patch_content: The fix patch content
            commit_content: The suspect commit content
            
        Returns:
            List of messages for the conversation
        """
        messages = []
        
        user_msg = (
            "You are an experienced Linux program analysis expert. "
            "I am working on analyzing the Linux kernel patches that fix vulnerabilities. "
            "I will give you the content of the patch and the content of a previous commit. "
            "You should analyze the patch and understand the logic of the corresponding "
            "vulnerability, then determine whether the given commit introduced the vulnerability. "
            f"The patch is:\n\n{patch_content}\n\n"
            f"The content of a previous commit:\n{commit_content}\n\n"
            "Analyzing the logic of the patch, determine whether the given commit "
            "introduced the vulnerability. If so, return True, otherwise, return False. "
            "If you return True, please attach a value (0-100) representing your confidence level, "
            "shown right after True, separated by a comma. "
            "If you return True, also explain why you think this commit introduced the vulnerability."
        )
        messages.append({"role": "user", "content": user_msg})
        
        return messages
    
    @staticmethod
    def build_which_commit_prompt(
        patch_content: str,
        commits_content: List[tuple]
    ) -> List[Dict[str, str]]:
        """
        Build prompt to identify which commit from a list introduced a vulnerability.
        
        Args:
            patch_content: The fix patch content
            commits_content: List of (commit_hash, content) tuples
            
        Returns:
            List of messages for the conversation
        """
        messages = []
        
        user_msg = (
            "You are an experienced Linux program analysis expert. "
            "I am working on analyzing the Linux kernel patches that fix vulnerabilities. "
            "I will give you the content of the patch and a list of previous commits with "
            "their contents. You should analyze the patch and understand the logic of the "
            "vulnerability, then determine which commit among the list introduced the "
            f"vulnerability. The patch is:\n\n{patch_content}\n\n"
            "The below are the lists of previous commits:\n"
        )
        
        for commit_hash, content in commits_content:
            user_msg += f"\n\n{commit_hash}\n{content}"
        
        user_msg += (
            "\n\nAnalyzing the logic of the patch, determine which commit introduced "
            "the vulnerability. Please attach the explanation of why you think that commit "
            "introduced the vulnerability and why others don't. "
            "If you are certain about the result, the answer should be one of the commits "
            "in the list. If you are not sure due to the limitation of code context, "
            "return 'I am not certain'. The last line of the answer should only include "
            "the commit id (or 'I am not certain') without any other characters."
        )
        
        messages.append({"role": "user", "content": user_msg})
        
        return messages
