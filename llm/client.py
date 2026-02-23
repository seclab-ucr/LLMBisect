"""
LLM API client for OpenAI-compatible models.
"""
import time
import logging
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass

from openai import OpenAI
from dotenv import load_dotenv

from ..config import get_config, LLMConfig

load_dotenv()

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    """Response from LLM API."""
    content: str
    success: bool
    error: Optional[str] = None
    tokens_used: int = 0


class LLMClient:
    """
    Client for interacting with LLM APIs.
    
    Handles rate limiting, retries, and error handling.
    """
    
    def __init__(self, config: Optional[LLMConfig] = None):
        """
        Initialize the LLM client.
        
        Args:
            config: LLM configuration (uses global config if not provided)
        """
        self.config = config or get_config().llm
        self.client = OpenAI()
    
    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
    ) -> LLMResponse:
        """
        Send a chat completion request.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            model: Model to use (defaults to config model)
            
        Returns:
            LLMResponse with the result
        """
        model = model or self.config.model
        
        # Apply rate limiting
        time.sleep(self.config.rate_limit_delay)
        
        # Handle model name variants
        if "--" in model:
            model = model.split("--")[0]
        
        return self._make_request(messages, model)
    
    def _make_request(
        self,
        messages: List[Dict[str, str]],
        model: str,
        retry: int = 0,
        last_error: Optional[str] = None,
    ) -> LLMResponse:
        """Make API request with retry logic."""
        try:
            response = self.client.chat.completions.create(
                model=model,
                messages=messages,
                top_p=self.config.top_p,
                frequency_penalty=self.config.frequency_penalty,
                presence_penalty=self.config.presence_penalty,
            )
            
            content = response.choices[0].message.content
            tokens = response.usage.total_tokens if response.usage else 0
            
            return LLMResponse(
                content=content,
                success=True,
                tokens_used=tokens
            )
            
        except Exception as e:
            error_msg = str(e)
            logger.error(f"LLM API error: {error_msg}")
            
            # Check if same error as before
            if last_error and error_msg[:60] == last_error[:60]:
                return LLMResponse(
                    content="",
                    success=False,
                    error=error_msg[:200]
                )
            
            # Retry unless context too long or max retries reached
            if retry < self.config.max_retries and "context_length_exceeded" not in error_msg:
                time.sleep(1)
                logger.info(f"Retrying request ({retry + 1}/{self.config.max_retries})")
                return self._make_request(messages, model, retry + 1, error_msg)
            
            return LLMResponse(
                content="",
                success=False,
                error=error_msg[:200]
            )
    
    def multi_turn_chat(
        self,
        conversation: List[Dict[str, str]],
        new_message: str,
        model: Optional[str] = None,
    ) -> Tuple[LLMResponse, List[Dict[str, str]]]:
        """
        Continue a multi-turn conversation.
        
        Args:
            conversation: Existing conversation history
            new_message: New user message to add
            model: Model to use
            
        Returns:
            Tuple of (response, updated conversation)
        """
        updated_conv = conversation + [{"role": "user", "content": new_message}]
        response = self.chat(updated_conv, model)
        
        if response.success:
            updated_conv.append({"role": "assistant", "content": response.content})
        
        return response, updated_conv


# Module-level convenience instance
_default_client: Optional[LLMClient] = None


def get_client() -> LLMClient:
    """Get or create the default LLM client."""
    global _default_client
    if _default_client is None:
        _default_client = LLMClient()
    return _default_client
