select concat(d.Prscrbr_NPI, '|', d.Brnd_Name, '|', d.Gnrc_Name) as detail_id,
       d.Prscrbr_NPI as provider_id, p.Prscrbr_State_Abrvtn as state,
       p.Prscrbr_Type as specialty, d.Brnd_Name as brand, d.Gnrc_Name as generic,
       date '2024-01-01' as data_year,
       d.Tot_Clms as claims, d.Tot_30day_Fills as fills, d.Tot_Drug_Cst as cost
from cms_raw.main.provider_drug d
join cms_raw.main.provider p using (Prscrbr_NPI)
