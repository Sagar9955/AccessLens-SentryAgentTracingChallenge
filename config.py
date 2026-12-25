"""Local configuration. Keys are never returned by the API."""
import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name('.env'))

@dataclass(frozen=True)
class Settings:
    base_url: str = field(default_factory=lambda: os.getenv('LLM_BASE_URL','https://api.groq.com/openai/v1').rstrip('/'))
    key: str = field(default_factory=lambda: os.getenv('LLM_API_KEY') or os.getenv('GROQ_API_KEY',''), repr=False)
    model: str = field(default_factory=lambda: os.getenv('LLM_MODEL','openai/gpt-oss-20b'))
    provider: str = field(default_factory=lambda: os.getenv('LLM_PROVIDER','groq'))
    dsn: str = field(default_factory=lambda: os.getenv('SENTRY_DSN',''), repr=False)
    capture_content: bool = field(default_factory=lambda: os.getenv('TRACE_SYNTHETIC_CONTENT','false').lower()=='true')
    free_tier: bool = field(default_factory=lambda: os.getenv('LLM_FREE_TIER','true').lower()=='true')
    input_usd_per_million: str = field(default_factory=lambda: os.getenv('INPUT_USD_PER_MILLION','0.17'))
    output_usd_per_million: str = field(default_factory=lambda: os.getenv('OUTPUT_USD_PER_MILLION','0.36'))
    price_model: str = field(default_factory=lambda: os.getenv('PRICE_MODEL','openai/gpt-oss-20b'))
    max_completion_tokens: int = 1024
