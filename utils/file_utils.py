"""
File I/O utilities.
"""
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional


def ensure_dir(path: str) -> None:
    """
    Ensure a directory exists, creating it if necessary.
    
    Args:
        path: Directory path to ensure exists
    """
    Path(path).mkdir(parents=True, exist_ok=True)


def save_json(data: Any, filepath: str, indent: int = 4) -> None:
    """
    Save data to a JSON file.
    
    Args:
        data: Data to serialize
        filepath: Output file path
        indent: JSON indentation level
    """
    ensure_dir(os.path.dirname(filepath) or ".")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=indent, ensure_ascii=False)


def load_json(filepath: str, default: Any = None) -> Any:
    """
    Load data from a JSON file.
    
    Args:
        filepath: Input file path
        default: Default value if file doesn't exist
        
    Returns:
        Parsed JSON data or default value
    """
    if not os.path.exists(filepath):
        return default
    
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def store_file_content(content: list, filepath: str) -> None:
    """
    Store lines to a file.
    
    Args:
        content: List of lines to write
        filepath: Output file path
    """
    ensure_dir(os.path.dirname(filepath) or ".")
    with open(filepath, "w", encoding="utf-8") as f:
        for line in content:
            f.write(line)


def append_json(data: Dict, filepath: str, key: str) -> None:
    """
    Append/update a key in a JSON file.
    
    Args:
        data: Data to add
        filepath: JSON file path
        key: Key to update
    """
    existing = load_json(filepath, {})
    existing[key] = data
    save_json(existing, filepath)
