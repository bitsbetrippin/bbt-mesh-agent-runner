---
name: python-math
description: Execute calculations with units, exact arithmetic and independent checks. Use for mathematical answers and quantitative source analysis.
---

Use `python_run` for calculations. Python's `fractions.Fraction`, `decimal.Decimal`, and installed SymPy are available. Keep units beside values. Convert watts and minutes to kWh explicitly: `Fraction(watts * minutes, 60000)`. A rate in cents/kWh yields cents, not dollars.

Check the computation a second way, for example summing integer watt-minutes separately before converting. For symbolic solutions, substitute each result into the original expression and check domain restrictions. Avoid rounding intermediate values; round only the requested display values. Save both machine-readable results and the derivation inputs. Do not claim success from mental calculation when the task requires execution.
