# Outputs — Value-Add Apartment Acquisition Model v0.967

All outputs on **Underwriting** unless noted. Recalculate first (SKILL.md Step 4) and confirm the error checks read "OK" before quoting anything: R24:R49, R62:R71, R80:R82, R93:R95, R217:R226 and R256 (subtotal checks read "Acq. Costs - OK", etc.).

## Property-level returns (rows 228–234)

### Levered IRR / EMx / profit — `J229` / `I229` / `K229`
**What it is:** XIRR and multiple of monthly net levered cash flow (row 229, dates row 216), property-level. The header E2 "Gross Levered IRR" displays J229; G2 displays I229.
**How to interpret:**
- **Gross** — before GP fees and promote. Never present as the LP return.
- Compare to unlevered J228: leverage is accretive only if J229 > J228.
- Most sensitive to post-reno rents (I114:I119), roll timing, terminal cap K167, and the SOFR curve.

### Unlevered IRR / EMx / profit — `J228` / `I228` / `K228`
Asset-level return on row 228. Use to judge the business plan independent of financing.

### Average cash-on-cash — `D231`
Weighted average of monthly CoC over the hold. Summary I27:K27 shows in-place / stabilized / sale-year CoC (stabilized and sale divide by equity invested at stabilization, J90).

### Yield-on-cost, market cap, development spread — `J232`, `J233`, `J234`
**What it is:**
- Untrended (I232): YoC = stabilized untrended NOI K148 ÷ all-in cost K49, vs. market cap today K166.
- Trended: YoC = J199 ÷ K49 vs. the interpolated stabilized cap J208; K232:K234 add the sale-year view.
- Spread = (YoC − cap) × 10,000 bps.

**How to interpret:**
- A positive spread means the renovation creates value at today's cap.
- The spread is the margin for construction, lease-up and rate risk.
- Anchor to the relationship (YoC must exceed the market cap by enough to pay for the risk) rather than to an absolute band.

**Pedagogical point:** Untrended YoC isolates the renovation's value creation from market rent growth; Trended mixes in growth. Make sure the user knows which one they are quoting.

## Operating summary (rows 120–162, J = in-place, K = stabilized, annual)
- `J120/K120` GPR · `G120/I120` average rent per unit · `J131/K131` TPI · `J134/K134` EGR · `J146/K146` opex · **`J148/K148` NOI** · `J153/K153` cash flow from operations · `J160/K160` debt service · `J161/K161` DSCR (trended) · `J162/K162` cash flow after financing.
- **In-place NOI J148 is the pricing basis.** It includes in-place concessions (G122) and pre-renovation rents. Never present it as stabilized.
- DSCR is a check only; loans are sized by LTC.

**Pedagogical point:** Vacancy and credit loss move from in-place to stabilized with the % of units rolled (rows 112–113), so a flat stabilized vacancy over the whole hold overstates early NOI.

## Reversion and valuation (rows 170–212)
- **`I199 / J199 / K199`** NOI: in-place / stabilized (trended) / sale-year forward-12.
- **`I208 / J208 / K208`** cap rates: market today / interpolated stabilized / terminal.
- **`I210 / J210 / K210`** values; per unit in row 211, per SF in row 212.
- **`D206:D210`** gross sale (= K210) → selling costs → net sale → loan payoff → equity proceeds.
- `F196:H196` implied tax rate (taxes ÷ value) for each column — useful when deciding whether to override K196.

**Pedagogical point:** Exit value uses the **forward 12 months after the sale month** (buyer's view), not trailing NOI. K171:K202 can be overridden line by line for buyer adjustments (e.g., tax reassessment at the sale price in K196). Any change flows K199 → K210 → D206 → every return.

**Pedagogical point:** J208 is an interpolated cap for the "stabilized value" snapshot. The sale uses the terminal cap K167.

## Budget, sources and uses
- `K28` acquisition · `K35` hard · `K44` soft · `K46` TPC w/o financing · `K49` all-in (Project_Cost_Total) · `K58` Total Uses (initial LTC basis; label changes to "before Operating Shortfall" when E64 ≠ K64).
- `K62/K63/K64` GP/LP/total equity before GP fees; `E64` including fees.
- `K67/K68/K69` loans; `G67` loan-to-purchase-price; `H69` LTC.

**Pedagogical point:** The funding order (D62:D68) deploys equity first, then debt, so the renovation is not funded by equity alone at the end. Interest carry and the equity timing both depend on it.

## Refinance (Refi mode only)
- `E98:F100` equity returned / still invested / total at refinance.
- `C88:C89` refi LTV on J210.
- `D93:E94` refi debt yield / DSCR. The senior row (93) uses Senior Loan 2 alone. The junior row (94) divides by total subsequent debt (H95) and total debt service (row 160), so read it as a **combined, through-the-junior** metric. That looks intentional, but confirm with the model author before calling it a bug.
- `J90` equity invested at stabilization.

## Partnership (rows 237–262)
- **LP:** `I255` net IRR · `H255` net EMx · `G255` average annual return.
- **GP:** `I254` IRR · `H254` EMx · `G254` average annual return.
- **Total:** `I256` / `H256`.
- `K248` GP distributions · `K249` GP fees (asset management, acquisition, disposition) · `K250` LP distributions · `K251` total.
- `K254/K255` GP/LP net profit.
- Net-of-fee status depends on **I235**.
- If H62 = 100% (`GP_Only?` TRUE), LP IRR and EMx show "NA".

**Summary tab returns mix two bases.** Summary N19:N20 (avg annual return) and P19 (GP IRR, via row 261) follow I235. O19, O20 and P20 read the What-If data table at H262:K262 (`{=TABLE(,I235)}`, block F260:K262), which always assumes fees are included. If I235 = "No", the Summary shows a mix — quote Underwriting rows 254–255 instead. In Context A the data table does not evaluate in LibreOffice, so rows 254–255 are the only reliable source.

**How to interpret:**
- Gross-to-net drag = J229 − I255. That is what the LP pays for fees and promote.
- GP IRR is large because GP equity is small; always pair it with GP dollars (K248 + K249).

**Pedagogical point:** This is a **European** (whole-fund) waterfall with IRR hurdles compounding annually (monthly effective rate in the backend). It is not a deal-by-deal American promote. I243:I245 are the promote only; the total GP split per tier is promote + (1 − promote) × GP share.

## Summary tab
- Breakeven occupancy E25/F25 (trended) · DSCR E26/F26 · CoC I27:K27.
- Sources & uses B29:K34; I29:I33 are labeled "/Buildable SF" but divide by average unit SF (Underwriting D120), so they are per SF of NRA.
- Valuation N29:P34.

## Metrics the model does not produce (compute from cells)
| Metric | Formula |
|---|---|
| Debt yield (initial) | NOI J148 (in-place) or K148/J199 (stabilized) ÷ **K69** |
| Going-in cap | J148 ÷ K24 (includes in-place concessions) |
| Price / unit; price / SF | K24 ÷ Units; K24 ÷ K14 |
| All-in basis / unit | K49 ÷ Units |
| Renovation ROI | ((I120 − G120) × 12) ÷ (K35 ÷ (Units × (1 − E120))) |
| Value creation | J210 − K49 |
| LTV at stabilization | K69 ÷ J210 |
| Equity / unit | K64 ÷ Units (E64 incl. fees) |
| NOI lift | J199 ÷ J148 − 1 |
| Exit vs all-in per unit | K211 vs K49 ÷ Units |
| GP promote $ | K248 − (GP share J237 × (K248 + K250)) — distributions above GP's pro-rata share |

Template renovation ROI: about $2,866/yr ÷ $15,000 ≈ 19%. Flag weak results, and premiums that push rents above the comp set.
