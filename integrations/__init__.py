from . import canva  # noqa: F401  (ensures built-in adapters are registered)
from .base import (CANVA_QUESTION, DesignPlatformAdapter, IntegrationResult, IntegrationUnavailable,  # noqa: F401
                   get_adapter, handoff, register_adapter)
