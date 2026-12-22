select concat(Prscrbr_Geo_Cd, '|', Brnd_Name, '|', Gnrc_Name) as state_drug_id,
       Prscrbr_Geo_Desc as state_name, Brnd_Name as brand, Gnrc_Name as generic,
       Opioid_Drug_Flag as opioid, Antbtc_Drug_Flag as antibiotic,
       date '2024-01-01' as data_year, Tot_Clms as claims, Tot_30day_Fills as fills, Tot_Drug_Cst as cost
from cms_raw.main.geography_drug
where Prscrbr_Geo_Lvl = 'State'
