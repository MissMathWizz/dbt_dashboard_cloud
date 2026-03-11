-- Time spine required by dbt Semantic Layer / MetricFlow
-- Generates one row per day from 2025-01-01 to 2027-12-31

with days as (
    {{ dbt_utils.date_spine(
        datepart = "day",
        start_date = "cast('2025-01-01' as date)",
        end_date   = "cast('2028-01-01' as date)"
    ) }}
)

select cast(date_day as date) as date_day
from days
