"""Discover only the five repository-owned skills; never treat workspace files as authority."""
import hashlib
from pathlib import Path

ROOT = Path(__file__).parent / 'skills'
CATALOG = {
    'workspace':'Create, read and edit task files; inspect the actual result.',
    'python-math':'Compute using Python and exact arithmetic; check units and independently verify results.',
    'coding-tests':'Implement Python code and execute tests, including boundary and rejection cases.',
    'documents':'Create DOCX and PDF documents; render and inspect layout and extracted content.',
    'tables-charts':'Create CSV/XLSX tables and labeled charts, and reopen them to verify stored values.',
}


def load(name):
    if name not in CATALOG:
        raise ValueError('unknown installed skill')
    return (ROOT / name / 'SKILL.md').read_text(encoding='utf-8')


def manifest():
    return [{'name':name, 'description':description, 'sha256':hashlib.sha256(load(name).encode()).hexdigest()}
            for name, description in CATALOG.items()]
