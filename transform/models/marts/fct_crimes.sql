-- The one place that decides what counts as a crime.
select
    offense_key,
    city,
    incident_id,
    incident_number,
    incident_code,
    incident_description,
    category,
    resolution,
    is_filed_online,
    incident_at,
    reported_at,
    police_district,
    analysis_neighborhood,
    latitude,
    longitude

from {{ ref('fct_offenses') }}
where is_crime
    and not is_supplement
