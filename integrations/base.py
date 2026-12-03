"""Design-platform integration interface (Canva today, Figma etc. later).

Kept separate from PDF generation on purpose: the core pipeline never imports a vendor SDK, and an
unavailable integration degrades to manual instructions instead of failing the build.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

CANVA_QUESTION = "Your Case Study is ready. Would you like to continue with Canva integration to edit your design?"


class IntegrationUnavailable(Exception):
    """Raised by adapters that cannot run in the current environment."""


@dataclass
class IntegrationResult:
    ok: bool
    message: str
    details: dict = field(default_factory=dict)


class DesignPlatformAdapter(ABC):
    name = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """True only if a real, authenticated connector is wired in."""

    @abstractmethod
    def requirements(self) -> dict:
        """Authentication / permission requirements, for documentation and user messages."""

    @abstractmethod
    def fallback_instructions(self) -> str:
        """Manual steps when the integration is unavailable."""

    def import_pdf(self, pdf_path: Path | str) -> IntegrationResult:
        return self._unavailable()

    def import_pages(self, page_paths: list[Path | str]) -> IntegrationResult:
        return self._unavailable()

    def _unavailable(self) -> IntegrationResult:
        return IntegrationResult(False, f"{self.name} integration is not available in this environment. " + self.fallback_instructions(),
                                 {"requirements": self.requirements()})


_REGISTRY: dict[str, type[DesignPlatformAdapter]] = {}


def register_adapter(cls: type[DesignPlatformAdapter]) -> type[DesignPlatformAdapter]:
    _REGISTRY[cls.name] = cls
    return cls


def get_adapter(name: str, **kwargs) -> DesignPlatformAdapter:
    if name not in _REGISTRY:
        raise KeyError(f"No integration named '{name}'. Registered: {sorted(_REGISTRY)}")
    return _REGISTRY[name](**kwargs)


def handoff(name: str = "canva", **kwargs) -> dict:
    """What the Skill tells the user after a successful build."""
    ad = get_adapter(name, **kwargs)
    available = ad.is_available()
    return {"question": CANVA_QUESTION, "integration": name, "available": available,
            "if_unavailable": None if available else ad.fallback_instructions(),
            "requirements": ad.requirements()}
