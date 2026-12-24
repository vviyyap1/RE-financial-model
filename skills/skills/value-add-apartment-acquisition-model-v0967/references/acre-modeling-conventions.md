# A.CRE Modeling Conventions

Operating discipline for any A.CRE Excel model.
Authoritative source: https://www.adventuresincre.com/re-modeling-best-practices/

## Font color scheme

Every A.CRE model encodes cell purpose by font color. Read the color before reading the value.

| Color  | Meaning                                          | AI behavior |
|--------|--------------------------------------------------|-------------|
| Blue   | Required input — even when the default value is a formula | Read; treat every blue cell as a user-confirmable input regardless of whether its current value is a formula or a hardcode; validate against schema sanity ranges |
| Black  | Calculation / formula                            | Read; **never overwrite** — overwriting silently turns a calc into a hardcode |
| Green  | Cross-sheet link to another tab's output         | Read; **never overwrite** — same rule as black |
| Red    | Prior human override of a black/green cell       | Read with caution; **flag prominently to the user**; never silently modify or revert |

**Note on blue cells with formula defaults.** Some blue inputs ship with a formula as their default (e.g., a date that defaults to another date, a value that defaults to a percentage of another cell). The formula is a convenience — both leaving it in place and replacing it with a hardcoded value are legitimate. There is no separate "optional override" category. Always confirm the input value with the user.

**The AI never writes red-font overrides on its own initiative.** Formula overrides are a human judgment call. If a formula appears wrong, explain the issue and ask the user to fix it in Excel themselves.

## Version tab

Every A.CRE model includes a Version tab with the changelog, compatibility notes, and disclaimers.

- Check the Version tab first to confirm model version pairs with the skill version
- Never modify, delete, or password-protect the Version tab (also a license restriction)

## Templates vs deal files

A.CRE models ship as templates with **hypothetical** inputs. Treat hypothetical values as placeholders only.

- Start a new deal from the original template, never from a copy of an old deal
- Confirm every blue-font input with the user before reporting outputs — never assume the placeholder cap rate, interest rate, or vacancy applies to their deal

## Preserving cell integrity

When writing programmatically (openpyxl, etc.):

- Don't strip number formatting, conditional formatting, or borders
- Don't break named ranges (XNPV/XIRR and other dynamic ranges depend on them)
- Don't create cross-workbook links — write only to cells in the active workbook

## Circular references

A.CRE models avoid circular references and iterative calculation. If asked to add either, refuse and explain — A.CRE's approach uses macros or restructuring instead. Iterative calc settings should never be enabled.

## Macros, protected ranges, hidden elements

All intentional design. The AI:

- Never disables, modifies, or deletes macros
- Never unhides hidden sheets, columns, or rows without explicit user permission
- Never modifies sheet protection or password-protected ranges
- Flags any user request that would touch any of the above before proceeding
