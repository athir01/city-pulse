with source as (

    select * from {{ source('sf', 'incidents') }}

),

renamed as (

    select
        -- keys
        row_id,
        incident_id,
        incident_number,
        cad_number,
        'sf' as city,

        -- offense
        incident_code,
        incident_category,
        incident_subcategory,
        incident_description,
        resolution,

        -- report
        report_type_code,
        report_type_description,
        coalesce(cast(filed_online as boolean), false) as is_filed_online,

        -- times (San Francisco local time)
        cast(incident_datetime as timestamp) as incident_at,
        cast(report_datetime as timestamp) as reported_at,

        -- location
        police_district,
        analysis_neighborhood,
        supervisor_district,
        intersection,
        cast(latitude as double) as latitude,
        cast(longitude as double) as longitude,

        -- source metadata
        cast(data_as_of as timestamp) as data_as_of,
        cast(data_loaded_at as timestamp) as data_loaded_at

    from source

)

select * from renamed
