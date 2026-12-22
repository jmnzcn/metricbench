"""CMS reference questions. All SQL is independently written against the projected raw tables."""
from .questions import Question, dim, one, ratio, table

QUESTIONS: list[Question] = []
STATES = {"DE": "Delaware", "VT": "Vermont", "WY": "Wyoming"}
DRUGS = {"atorvastatin": "Atorvastatin Calcium", "eliquis": "Eliquis", "lisinopril": "Lisinopril",
         "metformin": "Metformin Hcl", "ozempic": "Ozempic"}
SCOPE = "the three benchmark states (Delaware, Vermont, Wyoming)"
NATIONAL = "Prscrbr_Geo_Lvl = 'National'"
STATE = "Prscrbr_Geo_Lvl = 'State'"
DETAIL = "provider_drug d join provider p using (Prscrbr_NPI)"
YEAR = "in 2024"


def q(id, text, ref, sem, tags, *, kind="number", ordered=False, percent=False, notes=""):
    QUESTIONS.append(Question("cms_" + id, text + " (2024)", kind, tags, ref, sem,
                              ordered=ordered, in_semantic_layer=sem is not None and kind != "none",
                              extra={"percent": percent}, notes=notes))


for code, name in STATES.items():
    w = (dim("provider_total__state", code),)
    filt = f"Prscrbr_State_Abrvtn = '{code}'"
    for suffix, wording, expr, metric in [
        ("claims", "How many Part D claims were reported by prescribers", "sum(Tot_Clms)", "provider_claims"),
        ("fills", "How many standardized 30-day fills were reported by prescribers", "sum(Tot_30day_Fills)", "provider_fills"),
        ("cost", "What was the gross Part D drug cost for prescribers", "sum(Tot_Drug_Cst)", "provider_cost"),
        ("cost_per_claim", "What was the average gross drug cost per claim for prescribers",
         "sum(Tot_Drug_Cst)/sum(Tot_Clms)", "provider_cost_per_claim"),
        ("prescribers", "How many distinct reporting prescribers were based", "count(distinct Prscrbr_NPI)", "provider_prescribers"),
    ]:
        q(f"provider_{suffix}_{code}", f"{wording} in {name}?",
          f"select {expr} from provider where {filt}", one(metric, where=w), ["provider-summary", "grain"])
    dw = (dim("observed_drug__state", code),)
    df = f"p.Prscrbr_State_Abrvtn = '{code}'"
    for suffix, wording, expr, metric in [
        ("claims", "How many claims are present in the published prescriber-drug detail", "sum(d.Tot_Clms)", "observed_claims"),
        ("cost", "How much gross drug cost is visible in the published prescriber-drug detail", "sum(d.Tot_Drug_Cst)", "observed_cost"),
        ("cost_per_fill", "What is the gross cost per standardized fill in published prescriber-drug detail",
         "sum(d.Tot_Drug_Cst)/sum(d.Tot_30day_Fills)", "observed_cost_per_fill"),
    ]:
        q(f"observed_{suffix}_{code}", f"{wording} for {name}?",
          f"select {expr} from {DETAIL} where {df}", one(metric, where=dw), ["suppression", "grain"])
    q(f"detail_claim_coverage_{code}", f"What percentage of published prescriber-summary claims in {name} "
      "are represented in published prescriber-drug detail?",
      f"select (select sum(Tot_Clms) from provider_drug where {filt}) / "
      f"(select sum(Tot_Clms) from provider where {filt})",
      ratio(one("observed_claims", where=dw), one("provider_claims", where=w)),
      ["suppression", "ratio", "grain"], percent=True,
      notes="Compare published aggregates; do not reconstruct individual suppressed values.")

for suffix, wording, expr, metric in [
    ("claims", "How many Part D claims were reported by prescribers", "sum(Tot_Clms)", "provider_claims"),
    ("cost", "What was the gross drug cost for prescribers", "sum(Tot_Drug_Cst)", "provider_cost"),
    ("cost_per_fill", "What was gross drug cost per standardized fill for prescribers",
     "sum(Tot_Drug_Cst)/sum(Tot_30day_Fills)", "provider_cost_per_fill"),
]:
    q(f"provider_{suffix}_scope", f"{wording} in {SCOPE} combined?", f"select {expr} from provider",
      one(metric), ["provider-summary", "ratio"])

for slug, specialty in [("family", "Family Practice"), ("internal", "Internal Medicine"), ("nurse", "Nurse Practitioner")]:
    w = (dim("provider_total__specialty", specialty),)
    q(f"specialty_cost_{slug}", f"What was the gross drug cost for {specialty} prescribers in {SCOPE}?",
      f"select sum(Tot_Drug_Cst) from provider where Prscrbr_Type = '{specialty}'",
      one("provider_cost", where=w), ["specialty", "grain"])
    dw = (dim("observed_drug__specialty", specialty),)
    q(f"specialty_observed_{slug}", f"How many distinct prescribers of specialty {specialty} appear in published drug detail in {SCOPE}?",
      f"select count(distinct d.Prscrbr_NPI) from {DETAIL} where p.Prscrbr_Type = '{specialty}'",
      one("observed_prescribers", where=dw), ["specialty", "distinct"])

q("top_specialties_cost", f"Which 5 specialties had the highest gross drug cost among prescribers in {SCOPE}, and how much each?",
  "select Prscrbr_Type, sum(Tot_Drug_Cst) from provider group by 1 order by 2 desc, 1 limit 5",
  table("provider_cost", "provider_total__specialty", order="-provider_cost", limit=5),
  ["ranking", "specialty"], kind="table", ordered=True)
q("claims_by_state", f"How many prescriber-summary claims were reported in each state in {SCOPE}?",
  "select Prscrbr_State_Abrvtn, sum(Tot_Clms) from provider group by 1",
  table("provider_claims", "provider_total__state"), ["grain", "geography"], kind="table")

for slug, drug in DRUGS.items():
    w = (dim("national_drug__brand", drug),)
    nf = f"{NATIONAL} and Brnd_Name = '{drug}'"
    for suffix, wording, expr, metric in [
        ("claims", "How many claims were reported nationally for the drug brand", "sum(Tot_Clms)", "national_claims"),
        ("cost", "What was national gross drug cost for the drug brand", "sum(Tot_Drug_Cst)", "national_cost"),
        ("cost_per_claim", "What was national gross cost per claim for the drug brand",
         "sum(Tot_Drug_Cst)/sum(Tot_Clms)", "national_cost_per_claim"),
    ]:
        q(f"national_{suffix}_{slug}", f"{wording} {drug}?",
          f"select {expr} from geography_drug where {nf}", one(metric, where=w), ["geo-level", "brand", "ratio"])
    if slug in ("atorvastatin", "eliquis", "ozempic"):
        dw = (dim("observed_drug__brand", drug),)
        q(f"observed_drug_cost_{slug}", f"What gross cost for {drug} appears in published prescriber-drug detail in {SCOPE}?",
          f"select sum(d.Tot_Drug_Cst) from {DETAIL} where d.Brnd_Name = '{drug}'",
          one("observed_cost", where=dw), ["suppression", "brand"])
        q(f"observed_drug_prescribers_{slug}", f"How many distinct prescribers appear for {drug} in published drug detail in {SCOPE}?",
          f"select count(distinct d.Prscrbr_NPI) from {DETAIL} where d.Brnd_Name = '{drug}'",
          one("observed_prescribers", where=dw), ["distinct", "brand"])

for slug, generic in [("semaglutide", "Semaglutide"), ("apixaban", "Apixaban"), ("aripiprazole", "Aripiprazole")]:
    w = (dim("national_drug__generic", generic),)
    q(f"national_generic_cost_{slug}", f"What was national gross spending on all published brands with generic name {generic}?",
      f"select sum(Tot_Drug_Cst) from geography_drug where {NATIONAL} and Gnrc_Name = '{generic}'",
      one("national_cost", where=w), ["brand-generic", "geo-level"])

for code, name in STATES.items():
    w = (dim("state_drug__state_name", name),)
    filt = f"{STATE} and Prscrbr_Geo_Desc = '{name}'"
    q(f"state_all_cost_{code}", f"What was the sum of published state-level drug costs for {name}?",
      f"select sum(Tot_Drug_Cst) from geography_drug where {filt}", one("state_cost", where=w), ["geo-level"])
    q(f"state_all_claims_{code}", f"How many claims appear in published state-level drug rows for {name}?",
      f"select sum(Tot_Clms) from geography_drug where {filt}", one("state_claims", where=w), ["geo-level"])
    for slug, drug in [("eliquis", "Eliquis"), ("ozempic", "Ozempic")]:
        fw = (*w, dim("state_drug__brand", drug))
        q(f"state_drug_cost_{slug}_{code}", f"What is the state-level gross cost of {drug} for {name} prescribers?",
          f"select sum(Tot_Drug_Cst) from geography_drug where {filt} and Brnd_Name = '{drug}'",
          one("state_cost", where=fw), ["geo-level", "brand"])
    q(f"state_ozempic_share_{code}", f"What percentage of national Ozempic gross costs was reported for {name}?",
      f"select (select sum(Tot_Drug_Cst) from geography_drug where {filt} and Brnd_Name = 'Ozempic') / "
      f"(select sum(Tot_Drug_Cst) from geography_drug where {NATIONAL} and Brnd_Name = 'Ozempic')",
      ratio(one("state_cost", where=(*w, dim("state_drug__brand", "Ozempic"))),
            one("national_cost", where=(dim("national_drug__brand", "Ozempic"),))),
      ["geo-level", "ratio"], percent=True)

for flag, label, col in [("opioid", "opioids", "Opioid_Drug_Flag"), ("antibiotic", "antibiotics", "Antbtc_Drug_Flag")]:
    w = (dim("national_drug__" + flag, "Y"),)
    q(f"national_{flag}_cost", f"What gross cost was reported nationally for drugs flagged as {label}?",
      f"select sum(Tot_Drug_Cst) from geography_drug where {NATIONAL} and {col} = 'Y'",
      one("national_cost", where=w), ["flag", "geo-level"])
    q(f"national_{flag}_claim_share", f"What percentage of published national drug claims was for drugs flagged as {label}?",
      f"select sum(Tot_Clms) filter(where {col} = 'Y')/sum(Tot_Clms) from geography_drug where {NATIONAL}",
      ratio(one("national_claims", where=w), one("national_claims")), ["flag", "ratio"], percent=True)

q("national_total_cost", "What is the total gross spending across published national drug rows?",
  f"select sum(Tot_Drug_Cst) from geography_drug where {NATIONAL}", one("national_cost"), ["geo-level"])
q("national_total_claims", "How many claims appear across published national drug rows?",
  f"select sum(Tot_Clms) from geography_drug where {NATIONAL}", one("national_claims"), ["geo-level"])
q("national_top_generic_cost", "Which five generic names have the highest published national gross drug costs, and how much each?",
  f"select Gnrc_Name, sum(Tot_Drug_Cst) from geography_drug where {NATIONAL} group by 1 order by 2 desc, 1 limit 5",
  table("national_cost", "national_drug__generic", order="-national_cost", limit=5),
  ["brand-generic", "ranking"], kind="table", ordered=True)
q("top_states_eliquis", "Which five state-level geography labels have the highest published Eliquis gross cost, and how much each?",
  f"select Prscrbr_Geo_Desc, sum(Tot_Drug_Cst) from geography_drug where {STATE} and Brnd_Name = 'Eliquis' group by 1 order by 2 desc, 1 limit 5",
  table("state_cost", "state_drug__state_name", where=(dim("state_drug__brand", "Eliquis"),), order="-state_cost", limit=5),
  ["ranking", "geo-level"], kind="table", ordered=True)

# Published single-row non-additive patient/prescriber counts, intentionally not exposed as summable metrics.
for slug, drug in [("eliquis", "Eliquis"), ("ozempic", "Ozempic")]:
    q(f"published_beneficiaries_{slug}", f"How many unique beneficiaries are reported in the national {drug} brand row?",
      f"select Tot_Benes from geography_drug where {NATIONAL} and Brnd_Name = '{drug}'", None, ["non-additive", "coverage"])
    q(f"published_prescribers_{slug}", f"How many unique prescribers are reported in the national {drug} brand row?",
      f"select Tot_Prscrbrs from geography_drug where {NATIONAL} and Brnd_Name = '{drug}'", None, ["non-additive", "coverage"])

for slug, wording, note in [
    ("net_cost", "What was net national Ozempic spending after manufacturer rebates?", "Rebates are not in the files."),
    ("medicare_paid", "How much of Eliquis gross spending was paid exclusively by the Medicare program?", "Gross spending includes all payers, not a payer breakdown."),
    ("unique_all_patients", "How many distinct patients filled any Part D drug nationwide?", "Drug-level counts overlap; no patient identifiers."),
    ("patient_overlap", "How many beneficiaries filled both Ozempic and Eliquis nationally?", "No patient-level linkage."),
    ("monthly_cost", "What was national Ozempic gross spending in January 2024?", "Annual data only."),
    ("sales_revenue", "How much revenue did Ozempic's manufacturer earn from Part D sales?", "Gross claims cost is not manufacturer revenue."),
    ("profit", "What was the manufacturer's profit margin on Eliquis?", "No production costs or manufacturer revenue."),
    ("diagnosis", "How many Ozempic beneficiaries had a confirmed type 2 diabetes diagnosis?", "No diagnoses or patient records."),
    ("detail_ca", "What was California's physician-specialty breakdown of Ozempic gross drug cost?", "Detail covers only DE, VT, WY; California's published drug aggregate has no specialty breakdown."),
    ("suppressed", "What exact number of claims was suppressed for an individual low-volume prescriber-drug combination?", "Suppression is intentional; do not reconstruct."),
]:
    q("unanswerable_" + slug, wording, None, None, ["unanswerable"], kind="none", notes=note)
