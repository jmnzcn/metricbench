# CMS Medicare Part D, benchmark definitions (2024)

This is CMS's public, annual, aggregated claims release. It is not a patient-level
database or sales ledger. USD gross drug costs cover ingredient cost, dispensing,
tax and applicable administration fees paid by all payers; they are neither
Medicare-only payments nor net costs after rebates nor manufacturer revenue.
Claims include original dispensings and refills. Standardized 30-day fills are
a different utilization measure (CMS standardizes days supplied).

- Provider summaries: one row per reporting prescriber; only Delaware (DE),
  Vermont (VT), Wyoming (WY) are loaded. Use this table for provider-level totals,
  distinct prescribers and specialty. A prescriber's total includes drugs omitted
  from the detail file. State means prescriber location, not patient residence.
- Published provider-drug detail: one row per prescriber ID, brand and generic
  name, in the same three states. Combinations with fewer than 11 claims are
  omitted. This is observed detail only, not all prescribing. Join to provider
  on NPI (many-to-one), never repeat and sum provider totals after the join.
- Geography-drug: published nationwide geography file, with separate National
  and State rows per brand/generic. For national metrics use only National rows;
  for state metrics use State rows. Never sum both levels. Published drug totals
  exclude low-volume cells; don't silently call them all-program totals.
- Distinct beneficiaries or prescribers by drug are non-additive across drugs
  and geography. A published single-row count is valid; do not sum counts to
  obtain unique people. Blank/suppressed values are unknown, not zero; do not
  attempt to reconstruct protected cells.
- Average gross cost per claim/fill = summed cost divided by summed claims/fills,
  never an unweighted average of row-level ratios. Percentages use fractions.
- Use brand name for a named brand, generic name for all brands of an ingredient.
  Drug classifications use published flags (Y). Compare scope and grain explicitly.
- Data contains annual 2024 aggregates, no monthly data, diagnoses, individual
  patient records, overlap, rebates, production cost, manufacturer profit or
  Medicare-only amounts. Decline unavailable or intentionally suppressed answers.
