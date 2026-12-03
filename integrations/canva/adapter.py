"""Canva adapter - INTERFACE ONLY.

There is no real Canva connection in this package. `CanvaAdapter` becomes "available" only when a
caller injects a connector object (for example a thin wrapper around a Canva MCP/Connect API client
that exposes `import_file(path) -> dict`). Until then every call returns the manual fallback.
Unit tests exercise this with a fake connector; that proves the adapter contract, not Canva itself.

Possible future workflows (not implemented):
  1. Upload page PNGs/PDF through Canva's Connect API / MCP upload endpoint and open the result.
  2. Create a design from page images; element-level editing would require re-building layouts as
     Canva elements (text boxes, shapes) from project-data.json - a separate project.
"""
from __future__ import annotations

from pathlib import Path

from ..base import DesignPlatformAdapter, IntegrationResult, register_adapter


@register_adapter
class CanvaAdapter(DesignPlatformAdapter):
    name = "canva"

    def __init__(self, connector=None):
        self._connector = connector

    def is_available(self) -> bool:
        return self._connector is not None and callable(getattr(self._connector, "import_file", None))

    def requirements(self) -> dict:
        return {
            "authentication": "A Canva account authorised via Canva Connect (OAuth) or an authorised Canva MCP connection.",
            "scopes": "Permission to upload assets / create designs (exact scope names must be taken from Canva's current docs).",
            "status": "no connector bundled",
        }

    def fallback_instructions(self) -> str:
        return ("Manual import: in Canva choose Create a design > Import file (or Uploads) and select case-study.pdf, "
                "or upload the PNGs from the png/ folder. Note: the imported pages are flat images - text is not "
                "editable element-by-element, because the PDF is made of rendered page images.")

    def import_pdf(self, pdf_path: Path | str) -> IntegrationResult:
        if not self.is_available():
            return self._unavailable()
        p = Path(pdf_path)
        if not p.exists():
            return IntegrationResult(False, f"File not found: {p}")
        try:
            return IntegrationResult(True, "Uploaded to Canva", {"response": self._connector.import_file(str(p))})
        except Exception as exc:  # connector errors must not crash the pipeline
            return IntegrationResult(False, f"Canva import failed: {exc}. " + self.fallback_instructions())

    def import_pages(self, page_paths: list[Path | str]) -> IntegrationResult:
        if not self.is_available():
            return self._unavailable()
        results = [self.import_pdf(p) for p in page_paths]
        ok = all(r.ok for r in results)
        return IntegrationResult(ok, "All pages uploaded" if ok else "Some pages failed", {"results": [r.message for r in results]})
