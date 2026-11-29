---
name: monthly-revenue
description: Summarize Chairtime's completed booking revenue for a YYYY-MM month, with stylist totals, missing prices, and a comparison with the previous month.
---

# Monthly revenue

From the repository root, use `.venv/bin/python` and import `DATABASE` and `connect` from `app.py`. Use the local Chairtime database unless the user supplies another path. Check that the database file exists before opening it. If it is missing or unreadable, tell the user which file you could not read. Set `PRAGMA query_only = ON` on the connection before querying.

Validate the requested month as `YYYY-MM`. Compute the first day of the previous, requested, and following calendar months, including across year boundaries. Pass the previous and following starts as ISO date strings to this query. Grouping by the appointment's start month matches the app's local calendar.

```sql
SELECT substr(starts_at, 1, 7) AS month, stylist,
       COALESCE(SUM(price_cents), 0) AS revenue_cents,
       COUNT(*) AS completed,
       COUNT(*) - COUNT(price_cents) AS missing
FROM bookings
WHERE status = 'completed' AND starts_at >= ? AND starts_at < ?
GROUP BY month, stylist
ORDER BY month, stylist
```

Sum the stylist rows for each month's totals and use zeros for a month with no rows. Completed bookings with a missing price count as bookings. A recorded price of zero is a known price. Keep arithmetic in cents and format amounts to two decimal places, as in the app.

Write one short paragraph for the salon owner. Give the requested month's total completed revenue, each stylist's revenue and completed booking count, and the salon-wide count of completed bookings with missing prices. If there are no completed bookings, say so. Compare recorded revenue with the previous calendar month by naming that month, giving its revenue and the amount revenue rose or fell, or saying it held steady.
