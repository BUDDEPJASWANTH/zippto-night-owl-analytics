# 20-minute AI walkthrough guide

## Suggested order

1. **Data cleaning (4 min):** `src/analysis.py`. Explain exact-row deduplication followed by one canonical row per `order_id`; app preferred when app and legacy POS copies coexist. Explain why UTC conversion must happen before the IST night-window classification. Show the quality log and the raw-to-cleaned row counts.
2. **Unit economics (5 min):** Explain `net_revenue = 22% × (GMV − discount) + delivery_fee`; subtract rider cost by order hour and ₹7 packaging. Explain why fixed night-store costs are counted for every enabled store-night, including zero-order store-nights, and then divided by night orders. Show night −₹21.52 vs day +₹97.17.
3. **Experiment (5 min):** Show assigned-user denominator, including zero-order users. Explain city and pre-launch balance checks; report conversion, frequency, AOV and margin with Welch tests and 95% confidence intervals. Discuss the narrowing weekly treatment/control frequency gap.
4. **Dashboard (3 min):** Demonstrate city, hour band, week and experiment-group filters, then drill into the contribution chart and 12-question answer table.
5. **AI judgment / limitations (3 min):** Explain where AI helped, how every number was checked against raw data and SQLite, and the first draft's missed repeated order-ID issue. Mention the supplied cost-sheet formula and forecast limitations.

## Questions to be ready for

- Why did you convert timestamps before defining night? Because a UTC timestamp near midnight can move to a different IST calendar date/hour; the business definition is explicitly IST.
- Why deduplicate by order ID after exact duplicates? Because 2,569 repeated order-ID rows remained after exact-row removal: 1,547 IDs had both app and legacy POS records, while 1,022 same-source groups differed only by city alias. The pipeline keeps the app row when both systems exist, then normalizes city names.
- Why include store-nights with no orders? They still incur the fixed ₹2,300 cost and omitting them would overstate night profitability.
- Does free delivery create more customers? Not significantly on the night-conversion outcome in this experiment (p≈0.377). It does increase order frequency, but the margin per assigned user is worse.
- What is uncertain? The treatment gap decays over the observed weeks, the forecast is a simple linear baseline, and the cost sheet does not specify a separate refund adjustment to net revenue.
