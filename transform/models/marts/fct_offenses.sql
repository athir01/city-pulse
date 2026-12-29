with incidents as (

    select * from {{ ref('stg_sf__incidents') }}

),

category_map as (

    select * from {{ ref('sf_category_map') }}

),

code_overrides as (

    select * from {{ ref('sf_code_overrides') }}

)

select
    -- keys
    incidents.city || '-' || incidents.row_id as offense_key,
    incidents.city,
    incidents.incident_id,
    incidents.incident_number,

    -- offense: a code override wins over the category map
    incidents.incident_code,
    incidents.incident_description,
    incidents.incident_category as source_category,
    coalesce(code_overrides.category, category_map.category) as category,
    coalesce(code_overrides.is_crime, category_map.is_crime) as is_crime,
    incidents.resolution,

    -- report
    incidents.report_type_code in ('IS', 'VS') as is_supplement,
    incidents.is_filed_online,

    -- times
    incidents.incident_at,
    incidents.reported_at,

    -- location
    incidents.police_district,
    incidents.analysis_neighborhood,
    incidents.latitude,
    incidents.longitude

from incidents
left join category_map
    on coalesce(incidents.incident_category, 'Uncategorized') = category_map.source_category
left join code_overrides
    on incidents.incident_code = code_overrides.incident_code
