# Canva integration (future-ready, not implemented)

Status: **no Canva connection ships with this Skill.** `integrations/base.py` defines `DesignPlatformAdapter`; `integrations/canva/adapter.py` is an interface that becomes "available" only if a caller injects a connector with `import_file(path)`. Tests use a fake connector to prove the contract only.

After a build ask: "Your Case Study is ready. Would you like to continue with Canva integration to edit your design?"

If the user says yes:
1. Check this session's tools for a genuine Canva connector. If present you may try its upload/import tools with `case-study.pdf` or the PNGs, and report exactly what happened (do not claim editability you did not verify).
2. Otherwise give the manual route: Canva > Create a design > Import file (or Uploads) > `case-study.pdf` (or the `png/` pages).
3. Be explicit: pages import as **flat images**; text is not editable element-by-element. For editable text, rebuild layouts in Canva using `png/` pages as reference and copy text from `project-data.json`.

Required for a future real adapter: Canva account authorisation (Connect API OAuth or an authorised MCP connection) with permission to upload assets / create designs - take exact scope names from Canva's current documentation.
