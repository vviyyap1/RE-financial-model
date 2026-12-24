# Recalculation Handling

> **Context note.** This file applies only to **Context A** — chat or Cowork sessions where you operate the workbook via openpyxl. In **Context B** (Claude in Excel), Excel's native calc engine handles recalculation transparently and this file does not apply.

## The problem

`openpyxl` does not have a calculation engine. When you load an `.xlsx` file with `openpyxl`, formulas are returned as **strings** (`load_workbook(..., data_only=False)`) or as their **last-cached values** (`load_workbook(..., data_only=True)`). The cached values are whatever Excel computed the last time the file was saved.

This means:

1. The moment you write a new value to an input cell, every formula that depends on it has a **stale cached value** until the workbook is reopened in Excel (or recalculated by another engine).
2. Reading any output immediately after writing an input returns the old cached value — not the new one.
3. Reporting that stale value to the user as "your answer is X" is **the worst possible failure mode** for any financial model skill — it produces a confidently wrong investment recommendation.

You must handle this before reading any output.

## Pattern A — LibreOffice headless recalc (preferred)

If a code execution environment with LibreOffice is available, recalculate the file headlessly after writing inputs and before reading outputs.

```python
import subprocess
from pathlib import Path

def recalc_xlsx(path: str) -> str:
    """Open in LibreOffice, force recalc, save, return path to recalc'd file."""
    src = Path(path).resolve()
    out_dir = src.parent / "recalc"
    out_dir.mkdir(exist_ok=True)

    result = subprocess.run(
        [
            "soffice",
            "--headless",
            "--calc",
            "--convert-to", "xlsx",
            "--outdir", str(out_dir),
            str(src),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(f"LibreOffice recalc failed: {result.stderr}")

    return str(out_dir / src.name)
```

**Caveats:**
- LibreOffice's calculation engine is mostly Excel-compatible but not 100%. Common functions used by A.CRE models — `XNPV`, `XIRR`, `EOMONTH`, `EDATE`, `OFFSET`, `INDEX/MATCH`, `FV`, `PMT`, `SUMPRODUCT`, `SUMIF` — all work correctly. If you encounter a function that doesn't recalc properly, fall back to Pattern B.
- Named ranges are handled correctly.
- Recalc adds ~3-10 seconds per run. Batch input changes before recalc — don't recalc after every single cell write.

**Sandbox-safe wrapper:**
If `soffice` hangs in your sandbox (because `AF_UNIX` socket access is blocked), use the wrapper at `/mnt/skills/public/pptx/scripts/office/soffice.py` if available — same idea works for xlsx. If neither works, switch to Pattern B.

## Pattern B — User-mediated recalc (fallback)

If headless recalc isn't available or doesn't produce trustworthy values, hand the file back to the user:

```
I've updated the inputs you gave me. To get the recalculated values:
  1. Download the updated file: [link]
  2. Open it in Excel (Excel-only — Numbers and Google Sheets won't fully recalc)
  3. Save it (this triggers full recalculation)
  4. Re-upload it here and I'll interpret the outputs

This handoff is necessary because openpyxl can write to the file but can't
recalculate the formulas — that needs a real Excel engine.
```

This is slower but bulletproof. Use it for high-stakes runs where you want to be certain the user sees Excel's exact output.

## Pattern C — Compute critical outputs in Python (sanity check only)

For the most critical outputs in any model (the headline metrics — typically PV, IRR, Equity Multiple, or DSCR), you can recompute in Python as a sanity check independent of the file's calc state.

```python
import numpy as np
from scipy.optimize import brentq

def xnpv(rate, cashflows, dates):
    """XNPV: NPV with irregular dates."""
    t0 = dates[0]
    return sum(cf / (1 + rate) ** ((d - t0).days / 365.0) for cf, d in zip(cashflows, dates))

def xirr(cashflows, dates, guess=0.1):
    """XIRR: IRR with irregular dates."""
    return brentq(lambda r: xnpv(r, cashflows, dates), -0.99, 10.0)
```

Use this to **cross-check** the model's output, not to replace it. If your Python calc agrees with the file's cached value to within ~0.1%, the file is current. If it disagrees materially, the file is stale and you need to recalc per Pattern A or B.

## When in doubt, never report stale numbers

If you're unsure whether the file is current, **say so** rather than guessing. Acceptable language:

> "I've updated the inputs but I want to confirm the recalculation before quoting numbers. Give me a moment to recalc the file."

Or:

> "The model needs to recalculate before I can give you reliable outputs. Quickest path is for you to open the file in Excel, save, and reupload — should take under a minute."

Never silently report `data_only=True` cached values as if they reflect the new inputs. That's how a model skill produces a wrong answer that costs the user real money.

## Recalculation checklist

Before reporting any output:

- [ ] The file has been recalculated since the most recent input write
- [ ] The recalc method (A, B, or C) is appropriate for the stakes of the analysis
- [ ] If using Pattern A, the LibreOffice run completed successfully (`returncode == 0`)
- [ ] If reporting headline metrics, you've cross-checked at least one critical output via Pattern C as a sanity check
- [ ] If outputs look implausible, you've considered that the file may not have actually recalculated
