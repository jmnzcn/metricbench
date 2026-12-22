select Prscrbr_NPI as provider_id, Prscrbr_State_Abrvtn as state,
       Prscrbr_Type as specialty, date '2024-01-01' as data_year,
       Tot_Clms as claims, Tot_30day_Fills as fills, Tot_Drug_Cst as cost,
       Tot_Day_Suply as days
from cms_raw.main.provider
