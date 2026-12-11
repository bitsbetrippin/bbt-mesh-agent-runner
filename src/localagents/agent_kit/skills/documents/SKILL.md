---
name: documents
description: Create and verify DOCX and PDF reports from source material. Use when the requested deliverable is a real document with readable layout.
---

Installed libraries: `python-docx`, ReportLab and pypdf. Installed programs: LibreOffice Writer, `pdftoppm`, `pdftotext`, and DejaVu fonts. Use `python_run` to create files. Prefer headings, short paragraphs and tables with units; cite source record IDs beside facts they support. Distinguish source facts from conclusions.

Render DOCX with `subprocess.run(['libreoffice', '-env:UserInstallation=file:///tmp/bbt-lo', '--headless', '--convert-to', 'pdf', '--outdir', 'rendered', 'report.docx'], capture_output=True, text=True, timeout=40)`. Create `rendered` first. Create any separately requested PDF with ReportLab or deliver the converted PDF under the requested filename. Reopen DOCX and PDF, extract text, check expected sections and numeric results, and report page counts.

For preview, use `pdftoppm -scale-to 1200 -png report.pdf preview`. Render every page of both requested PDF and converted DOCX. The controller inspects preview images; text extraction alone does not establish visual correctness. Report preview paths and unresolved layout issues. Do not claim visual review if no image inspection occurred.
