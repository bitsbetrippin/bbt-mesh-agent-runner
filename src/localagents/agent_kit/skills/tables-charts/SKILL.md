---
name: tables-charts
description: Create CSV, XLSX and chart files with explicit units and verified stored values. Use for quantitative tables or chart deliverables.
---

Use Python `csv`, installed `openpyxl` and Matplotlib through `python_run`. Label columns and axes with units; include source IDs. Use `matplotlib.use('Agg')` before importing pyplot. Save PNG charts; never open a GUI. Close figures after saving.

Build each chart label from the same row as its plotted value. Print tick labels and values together and compare them with the source table before saving; a stale loop variable can silently repeat the last source key on every bar.

Reopen CSV and workbook to compare cells to independently calculated values. Openpyxl writes formulas but does not calculate them. Store calculated numeric values alongside any formulas, or calculate with headless LibreOffice and verify cached values. Do not present an uncalculated formula cell as a verified number. Apply number formats that match units and retain unrounded numeric values. Include a total only if summing rows is meaningful.
