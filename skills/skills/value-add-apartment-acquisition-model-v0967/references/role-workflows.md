# Role Workflows — Value-Add Apartment Acquisition Model v0.967

## Where this model is used
Acquisitions of existing apartment communities with a renovation business plan: interior upgrades, light-to-heavy repositioning, Class C→B or B→B+. Typical capital: sponsor GP co-invest plus LP equity, with a floating-rate bridge or renovation loan and an optional refinance at stabilization. Holds of 12–120 months, analyzed monthly.

**Calibration (rules of thumb to verify, not facts):**
- Light value-add (interiors only): lower $/unit, downtime well under 1 month, faster roll.
- Heavy value-add (systems, exteriors, amenities): much higher $/unit, 1+ month downtime, longer roll, higher vacancy and concessions during renovation, more contingency.
- C→B repositioning carries more lease-up and collections risk than B→B+.

---

## 1. Sponsor / acquisitions analyst
**User's question:** "What can I pay, and does the renovation business plan work?"
**Decision:** bid price and go / no-go on the business plan.

**Required inputs (collection order):**
1. Property description, F18 close date.
2. Purchase price K24; closing costs K25 (change %).
3. Renovation budget K31:K43 (from scope/bids); confirm what row 43 represents.
4. Unit mix B:G 114–119 from the rent roll; % already renovated E114:E119.
5. Post-renovation rents I114:I119 **from rent comps**.
6. Roll window K104:K105. Tell the user this also sets the sale month on Sell.
7. Growth D104:H109 (years 7–10 reuse year 6).
8. Downtime E121, lease length E122, concessions G122/I122, model units G123/I123, other income G/I 126–129.
9. Vacancy G132/I132, credit loss G133/I133.
10. Opex G/I 136–145 (from T12; taxes reassessed in I145); Basic vs Detailed.
11. Capex G/I 150, other capex J151:K151 and T151:EU151.
12. Debt H67:H68, F76:K77, E67, K48; refresh the curve in S75:EI75.
13. Refi vs Sell; refi terms if Refi.
14. Exit: K166, K167, K168; buyer-view K171:K202 if justified.

**Outputs (priority):**
1. Levered and unlevered IRR/EMx (J229/I229, J228/I228). Say explicitly that these are gross.
2. YoC vs market cap and spread (J232:J234).
3. In-place vs stabilized NOI and value (J148, J199, J210); value creation J210 − K49.
4. DSCR J161:K161, cash-on-cash D231 and Summary I27:K27, breakeven occupancy Summary E25:F25.
5. Renovation ROI; debt yield on K69.

**Interpretation rules:**
- Price off in-place NOI J148, not stabilized.
- Always state the renovation ROI and whether the premium is comp-supported.
- If K104:K105 changed, report the new sale month and hold.
- Flag the template SOFR curve if it wasn't refreshed.

**Common follow-ups:**
- *"What if the premium is lower?"* Change I114:I119, recalculate, and report IRR, YoC and value.
- *"Max price for X% IRR?"* Iterate K24 manually; there is no goal-seek table.
- *"Refi instead?"* Switch A84 (ask the user to click, or write A84 directly), confirm REFI? TRUE, and review E98:F100.

---

## 2. Sponsor structuring the GP/LP JV
**User's question:** "How do fees and promote split the profit, and is it marketable to LPs?"
**Decision:** term sheet for the LP.

**Required inputs:**
1. GP share H62, then set J242 = H62 unless a catch-up is intended.
2. Funding order D62:D68.
3. I235 include fees; F237 acquisition fee (% of K28); F238 disposition fee (% of D206); G237 asset management basis; G238 rate; I238 accrual.
4. F242 catch-up; H242 pref; H243:H244 hurdles; I243:I245 **promote only**.

**Outputs:**
1. LP I255/H255/G255.
2. GP I254/H254/G254 with dollars K248, K249.
3. Gross-to-net drag J229 − I255.
4. Net profit split K254:K256.

**Interpretation rules:**
- Translate the promote into total split (J243:J245) when explaining.
- If H62 ≠ J242, warn that Tier 1 isn't pro-rata and catch-up is live.
- Hurdles compound annually; there is no toggle for this.
- Quote returns from rows 254–255, not the Summary (O19:P20 mixes fee bases when I235 = "No").

**Common follow-ups:** "Fees vs promote?" Toggle I235, recalculate and compare. "Lower pref?" Change H242 and report LP and GP.

---

## 3. LP / capital allocator
**User's question:** "What do I actually earn, and what has to go right?"
**Decision:** commit / pass / negotiate terms.

**Required inputs:** the sponsor's model as provided. Verify the waterfall and fees (rows 235–245) against the term sheet. Then stress the post-reno rents I114:I119, terminal cap K167 (vs K166), roll timing, and the SOFR curve.

**Outputs:**
1. LP net IRR I255, EMx H255, average annual return G255.
2. Gross vs net drag.
3. The same returns under stress, run one scenario at a time.
4. Renovation ROI, YoC spread, exit cap spread K167 − K166.

**Interpretation rules:**
- E2 "Gross Levered IRR" is not the LP return.
- Confirm I235 = Yes before quoting net.
- Flag exit cap ≤ market cap, premiums without comps, and a stale curve.

**Common follow-ups:** "Downside?" Run premium −X%, cap +Y bps, roll +Z months, each with I255.

---

## 4. Student / Accelerator learner
**User's question:** "How does this mechanic work?"
Teach from the cells. Lessons:
- **Roll-to-market:** rows 108–110 and 114–119, K104:K105, % rolled.
- **Downtime:** row 121.
- **Funding order:** D62:D68.
- **European waterfall:** EW205:FB256 and rows 242–256.
- **Untrended vs trended YoC:** I232.
- **Forward-12 exit:** K171:K202.

Change one input, recalculate, and show the cascade. Explain the floating-rate mechanics (index + spread in bps), the IO period and refinancing.

---

## When the workflow doesn't fit
| Situation | Redirect |
|---|---|
| Stabilized / core apartment | A.CRE Apartment Acquisition Model |
| Ground-up multifamily | Apartment Development Model |
| For-sale condo | Condominium Development Model |
| Short-term rental | STR Acquisition Model |
| Hotel | Hotel Valuation Model |
| Office / retail / industrial | The A.CRE model for that property type |
| Owned asset: hold, sell or refi | Hold-Sell analysis |
| Actuals vs underwriting | Actual + Forecast DCF |
| Portfolio | Out of scope |

Also out of scope:
- More than 2 equity or 2 debt sources, or a preferred equity tranche.
- Holds over 120 months.
- Unit-by-unit rent roll.
- DSCR-constrained sizing.
- Tax modeling.
