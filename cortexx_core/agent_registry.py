from __future__ import annotations

from typing import Any

AGENTS: list[dict[str, Any]] = [
    {"id": "A01", "name": "Document Intake", "domain": "documents", "status": "planned"},
    {"id": "A02", "name": "OCR & Text Extraction", "domain": "documents", "status": "planned"},
    {"id": "A03", "name": "Spreadsheet Analyst", "domain": "data", "status": "implemented"},
    {"id": "A04", "name": "Data Profiler", "domain": "data", "status": "implemented"},
    {"id": "A05", "name": "Data Cleaner", "domain": "data", "status": "implemented"},
    {"id": "A06", "name": "Schema Designer", "domain": "database", "status": "implemented"},
    {"id": "A07", "name": "SQLite Data Engineer", "domain": "database", "status": "implemented"},
    {"id": "A08", "name": "PostgreSQL Connector", "domain": "database", "status": "implemented"},
    {"id": "A09", "name": "MySQL Connector", "domain": "database", "status": "implemented"},
    {"id": "A10", "name": "ETL Orchestrator", "domain": "pipelines", "status": "planned"},
    {"id": "A11", "name": "API Data Extractor", "domain": "integration", "status": "planned"},
    {"id": "A12", "name": "Quality Assurance", "domain": "quality", "status": "implemented"},
    {"id": "A13", "name": "Descriptive Analytics", "domain": "analytics", "status": "implemented"},
    {"id": "A14", "name": "Visualization Analyst", "domain": "analytics", "status": "implemented"},
    {"id": "A15", "name": "BI Report Builder", "domain": "reporting", "status": "implemented"},
    {"id": "A16", "name": "PDF Report Generator", "domain": "reporting", "status": "planned"},
    {"id": "A17", "name": "Presentation Builder", "domain": "reporting", "status": "planned"},
    {"id": "A18", "name": "Workflow Automator", "domain": "automation", "status": "planned"},
    {"id": "A19", "name": "Provenance & Audit", "domain": "governance", "status": "implemented"},
    {"id": "A20", "name": "Delivery Packager", "domain": "delivery", "status": "implemented"},
]
