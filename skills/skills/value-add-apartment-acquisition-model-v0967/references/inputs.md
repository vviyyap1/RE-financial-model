# Inputs — Value-Add Apartment Acquisition Model v0.967

All inputs are blue-font cells on **Underwriting** columns B:K unless noted. Column **M** holds assumption notes — write one (source + date) for every input you change. Month numbers: **0 = closing (column S)**, 1 = first month after closing.

## Property description (rows 7–18)
| Cell | Field | Type | Notes |
|---|---|---|---|
| `F7` | Unit of measure | SF / M2 | Changes labels; F11 becomes hectares if M2. |
| `G7` | Unit type | Unit/Bed/Room/Door | Label only. |
| `K7` | Company | text | |
| `F8` `K8` `F9` `K9` `F10` `K10` | Name, county, address, state, city, zip | text | Feed Summary header. |
| `F11` | Land area | acres | |
| `K11` `K12` | Buildings, average stories | count | |
| `F14` | Gross building area | SF | NRA (K14) is calculated from the unit mix. |
| `K15` `K16` | Structured / surface parking | spaces | |
| `F17` `K17` | Year built / renovated | year | |
| `F18` | Analysis start (closing) | date | **Always replace** — template 1/1/2026. |

## Budget (rows 24–48)
Each line: label (B), start month (E), end month (F), method (G), amount (K). B24 "Purchase Price" and B43 "Const. Mgmt" are fixed labels; other labels are blue.

| Block | Labels | Start/end | Method |
|---|---|---|---|
| Acquisition | `B25:B27` | `E24:F27` (template 0/0) | `G24:G27` Straight-Line |
| Hard | `B31:B34` | `E31:F34` (1/18; row 34 0/0) | `G31:G34` Schedule |
| Soft | `B38:B42` | `E38:F43` (1/18; row 42 0/0) | `G38:G43` Schedule |

- **Methods:** Straight-Line, S-Curve, Detail; hard/soft add **Schedule** (default) which **ignores E:F** and spends in proportion to units renovated per month (driven by K104:K105).
- **Detail** = user overwrites the monthly cells in that row (S:EU). Overwritten formulas are not restored by switching the method back — copy the formula from an untouched month in the same row.

| Cell | Line | Default | Guidance |
|---|---|---|---|
| `K24` | Purchase price | $62.5M | Always replace. |
| `K25` | Closing costs | `=K24*0.005` | Keep structure; change %. |
| `K26:K27` | [Item] | 0 | |
| `K31` | Renovation costs | `=+Units*15000` | **Always replace the $/unit** from scope/bids; keep structure. |
| `K32:K34` | Other renovation / [Item] | 0 | |
| `K38` | Architecture & Engineering | `=+K35*0.04` | Keep structure; change %. |
| `K39` | Construction Management | `=+K35*0.015` | |
| `K40` | Permitting | `=+Units*250` | |
| `K41` | Rebranding/Marketing | 380,000 | |
| `K42` | [Item] | 0 | |
| `K43` | Const. Mgmt | `=SUM(K38:K42,K35)*0.03` | **Ask what it represents** — possible double count with K39 and GP fees. |
| `K47` (+ `D47`, `G47`, `H47`) | Lender reserves | `=SUM(T144:AE145,T150:AE150)` = Y1 taxes + insurance + capex reserves; release at `G47 =Analysis_Period`, `H47` 100% | Keep unless term sheet differs. E47/F47 are formulas — leave them. |
| `K48` (+ `D48:F48`) | Financing costs | 225,000 | From loan quote. |

## Capital stack (rows 62–68, 75–77, 86–95)
| Cell | Field | Notes |
|---|---|---|
| `D62` `D63` | GP / LP funding order | 1–4. Template: GP 1, LP 2, senior 3, junior 4 (equity first). Same number = pari passu. |
| `H62` | GP equity share | 5%. **If changed, revisit J242.** LP share H63 = 1 − H62. At 100%, `GP_Only?` turns TRUE and LP returns show NA. |
| `F62:G62` | (not inputs) | Grey helper formulas: `G62 =H62=1` is the `GP_Only?` name; `F62 =G62=1`. There are no checkboxes in the file. |
| `B67:B68` | Loan labels | |
| `D67` `D68` | Senior / junior order | |
| `E67` `E68` | Exit fee | From loan quote. |
| `H67` `H68` | LTC | **On Total Uses K58**, not price. G67 shows loan-to-purchase-price. |
| `F76` | Senior term (mo) | `=IF(Toggle_Refi_Sell=0,Analysis_Period,F19)` — keep. |
| `G76` | IO (mo) | `=+F76` — keep unless quote differs. Must be ≤ term. |
| `H76` | Amort (mo) | 360; must be ≥ term. |
| `I76` | Fixed rate | Used **only** if J76 = Fixed Rate. |
| `J76` | Rate type | Variable → row 75 index + K76 spread. |
| `K76` | Spread | **Basis points** (200 = 2.00%). |
| `F77:K77` | Junior equivalents | F77 `=F76`, G77 `=+F77`. |
| `R75` | Index label | 30-Day Term SOFR. |
| `S75:EI75` | Forward curve, months 0–120 | Hardcoded and stale — **refresh** from the source linked in T74 (or the A.CRE Intelligence Hub rates source). EJ75:EU75 carry the last value forward by formula; leave them. |
| `R87`, `S87:EU87` | Refi index label and curve | Blue formulas (`=R75`, `=S75`…) — keep unless the refinance uses a different index. |
| `B88:B89` | Refi loan labels | |
| `D88` `D89` | Refi LTC | On **K49** Project_Cost_Total. Active only when Refi is selected and REFI? = TRUE. |
| `G88:K89` | Refi IO, amort, rate, type, spread | |
| `F93` `F94` | Refi fee % | |

## Growth and roll (rows 104–108)
| Cell | Field | Notes |
|---|---|---|
| `D104:H109` | Years 2–6 growth: current rent, post-reno rent, other income, opex ex-tax, taxes, capex | Annual. Year 1 (C) = 0; growth starts month 13. **Years 7–10 reuse the year-6 rate.** Template 2.5% — disclose if kept. |
| `K104` | Begin roll | Month number (0–132). |
| `K105` | Complete roll | Month number ≥ K104. **Also sets sale month on Sell (D168 = K105 + 12).** |
| `K108` | Custom Roll? | Label only; no formula reads it. A custom roll = overwrite PS114:PS119 across (advanced; confirm first). |

## Unit mix and revenue (rows 114–133)
| Cell | Field | Units | Notes |
|---|---|---|---|
| `B114:B119` | Unit type | text | |
| `C114:C119` | # units | units | Sum = Units (K13 = C120). |
| `D114:D119` | Avg SF | SF | |
| `E114:E119` | % already renovated | decimal | E120 = 100% → K109 "Stabilized". |
| `G114:G119` | In-place rent | $/unit/mo | From rent roll. |
| `I114:I119` | Post-reno rent | $/unit/mo | Default `=G×1.15`. **Never keep without rent comps.** Replace per type. |
| `E121` | Downtime | fraction of a month | |
| `E122` | Lease length | months | |
| `G122` / `I122` | Concessions in-place / stabilized | months free per lease | ÷ E122. From T12. |
| `G123` / `I123` | Model (non-revenue) units | # units | Not dollars. |
| `B126:B129` | Other income labels | text | |
| `G126:G129` / `I126:I129` | RUBS, Other, Parking, [Item] | **$/unit/MONTH** across all units | |
| `E132` | Vacancy method | Standard / Detailed | Detailed opens rows T112:EU113 for overwrite. |
| `G132` / `I132` | General vacancy | % of TPI | Submarket-sourced. |
| `G133` / `I133` | Credit loss | % of TPI | I133 `=+G133` — keep unless the plan improves collections. |

Vacancy and credit loss interpolate from in-place to stabilized with % rolled.

## Operating expenses and capex (rows 136–151)
In-place `G136:G145`, post-renovation `I136:I145`, capex reserves `G150` / `I150` — all **$/unit/YEAR** (except row 143). Labels `B150:B151` are blue.

| Row | Line | Template |
|---|---|---|
| 136 | R&M | 350 |
| 137 | Payroll | 1,100 |
| 138 | G&A | 300 |
| 139 | Marketing | 250 |
| 140 | Utilities | 700 |
| 141 | Contract services | 250 |
| 142 | Make ready | 200 |
| 143 | Management fee | 3% of **EGR** |
| 144 | Insurance | 275 |
| 145 | Property taxes | 1,800 / 2,400 |
| 150 | Capital reserves | 200 |
| `J151` / `K151` | Other capex, annual snapshot (in-place / stabilized) | 0 |
| `T151:EU151` | Other capex, monthly cash flow | 0 |

D145/E145 are **outputs** (effective tax rate as a decimal of value; 0.009 = 9 mills). J151/K151 feed only the J/K snapshot columns and the in-place reversion column; the monthly cash flow uses T151:EU151 — keep them consistent.

**Detailed mode (A135 = 0):** enter line items on Detail Expenses col E (in-place) and col L (post-reno); G/I 136–142, 144–145 become links (`=OpEx_x_Det`). Row 143 is unaffected.

## Reversion (rows 166–202, 232)
| Cell | Field | Notes |
|---|---|---|
| `D168` | Sale month | `=IF(Toggle_Refi_Sell=1,120,K105+12)`. Change hold via K105; overwriting D168 breaks Refi behavior. |
| `K166` | Market cap today | From sales comps. |
| `K167` | Terminal cap | |
| `K168` | Selling costs | % of gross sale. |
| `K171`, `K173:K174`, `K177:K180`, `K183:K184`, `K187:K196`, `K201:K202` | Sale-year line items | Annual $ for 12 months after sale (`=SUM(OFFSET($S[row],0,$D$168,1,12))`). Keep unless buyer-view adjustment (tax reassessment K196, one-time items, buyer mgmt/insurance, remaining concessions). Update M note; report impact on K210 and IRR. Subtotals are formulas. |
| `K172` | Downtime at sale | Hardcoded 0 (not an OFFSET formula). Restore to 0 if changed. |
| `I232` | YoC basis | Untrended / Trended. |

## Partnership (rows 235–245)
| Cell | Field | Notes |
|---|---|---|
| `I235` | Include GP fees | Yes/No. |
| `C237` `C238` | GP / LP names | |
| `F237` | Acquisition fee | % of total acquisition cost K28. |
| `F238` | Disposition fee | % of gross sale D206. |
| `G237` | Asset management fee basis | % of Total Cost / % of LP Equity / % of EGR. |
| `G238` | Asset management fee rate | Annual, charged monthly. |
| `I238` | Asset management fee accrues? | Yes/No. |
| `F242` | GP catch-up | Active only if J242 < GP share. **Not** pref compounding (hurdles compound annually by design). |
| `H242` | Pref hurdle | Annual IRR. |
| `J242` | Tier-1 GP split | Hardcoded 5%; should equal H62. |
| `H243` `H244` | Tier hurdles | H245 `=H244`. |
| `I243:I245` | **GP promote only** | Total split J = promote + (1−promote)×GP share. |

## Summary text
`Summary!F6:F10` strengths, `F12:F16` weaknesses, `L5` image/map frame (ask the user to insert the picture in Excel).

## Unit gotchas
- Spreads K76/K77/K88/K89 are **bps**; rates I76/I77/I88/I89 are decimals.
- Other income is **$/unit/month**; opex and reserves are **$/unit/year**; mgmt fee is % of EGR; vacancy and credit loss are % of TPI.
- K104/K105, E/F start/end, D168 are **month numbers**, not dates. Term, IO and amortization are in months.
- E121 is a **fraction of a month**; G/I 122 are months free per lease; G/I 123 are unit counts.
- LTC H67 applies to **K58 Total Uses**; refi LTC D88 applies to **K49**.
- Hurdles are annual IRRs.
- K171:K202 overrides are **annual forward-12 dollars**.

## Macros (cannot be run by the AI)
Running any macro clears Excel's undo stack.

- **Refi/Sell (A84):** the macro writes A84 and hides/unhides rows 86–100. Writing A84 directly is safe (the math updates; rows stay hidden). Reversible.
- **Basic/Detailed opex (A135):** NOT reversible.
  - *To Detailed:* writes `=OpEx_x_Det` links into G/I 136–142 and 144–145, sets A135 = 0, and unhides Detail Expenses. The Basic values are lost.
  - *To Basic:* pastes the current values as hardcodes, sets A135 = 1, and hides the tab.
  - **Record G/I 136–145 first.** Prefer asking the user to click the button. If replicating, do all three steps.
- **Add item:** inserts above the last row of the block with defaults. Add Other Income also adds the reversion row. User clicks.
- **Delete item:** deletes the **second-to-last** row of the block, regardless of selection. Data is lost.
  - Minimums: acquisition 2, hard 2, soft 3, unit types 2, other income 2.
  - Safer: set the line to 0, or reorder rows before deleting.
- **Show/Hide Annual CF (Summary A35):** visibility only.
- Never insert or delete rows manually; the macros track counters (EY28/35/43/113/125).

## Deal documents → cells
| Document | Cells |
|---|---|
| OM / T12 / rent roll | Rows 7–18, K24, B114:G119, E114:E119, G122, G123, G126:G129, G132:G133, G136:G145, Detail Expenses history Q:U |
| Renovation budget / scope | Rows 31–43, K104:K105, E121 |
| Loan quote / term sheet | H67:H68, F76:K77, E67:E68, K48, K47, row 75 index |
| Rent and sales comps | I114:I119, K166, K167 |
| Market reports | Growth D104:H109, vacancy G132/I132 |

## Required by workflow
| Input group | Sponsor/analyst | JV structuring | LP | Student |
|---|---|---|---|---|
| Property description, F18 | ● | ○ | ○ | ○ |
| Budget rows 24–48 | ● | ○ | review | ○ |
| Unit mix, rents, premium | ● | ○ | review/stress | ○ |
| Roll K104:K105, downtime | ● | ○ | review | ● (lesson) |
| Concessions, model units, other income | ● | ○ | review | ○ |
| Vacancy and credit loss | ● | ○ | review | ○ |
| Opex, taxes, capex | ● | ○ | review | ○ |
| Debt, curve, refi | ● | ● | review | ● (funding order) |
| Exit caps, selling costs, K171:K202 | ● | ○ | stress | ○ |
| GP fees, waterfall | ○ | ● | ● verify vs term sheet | ● (waterfall) |

● required to populate · ○ keep as given / confirm · review = verify the sponsor's figures
