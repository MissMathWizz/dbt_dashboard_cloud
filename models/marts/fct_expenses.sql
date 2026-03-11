with stg as (

    select * from {{ ref('stg_transactions') }}

),

final as (

    select
        *,

        -- Consolidated bucket for BI grouping
        case
            when category in ('EATOUT', 'HELADO')
                then 'Dining Out'
            when category in (
                'PROTEIN', 'F&V', 'STARCH', 'STARTCH', 'CREAMER', 'FOOD',
                'CRAVING', 'PB&J', 'SPICIES', 'SPECIES', 'OIL', 'AGUA', 'TEA',
                'JUNK FOOD', '突发奇想'
            )
                then 'Groceries & Food'
            when category in (
                'CLOTHING', '洗漱', 'BEAUTY', 'COSMETICS', 'RELAX',
                'SUPPLEMENT', 'ACCESSORY'
            )
                then 'Personal Care & Clothing'
            when category = 'TRANSPORTATION' or category = 'DIDI'
                then 'Transportation'
            when category in ('SERVICE', 'SUBSCRIPTION', 'TOP UP')
                then 'Services & Subscriptions'
            when category in ('RENT', 'CLEANING')
                then 'Housing'
            when category = 'HEALTH'
                then 'Health'
            when category in ('ENTERTAINMENT', 'ACTIVITY')
                then 'Entertainment & Other'
            when category = 'EDUCATION'
                then 'Education'
            else 'Other'
        end as super_category

    from stg

)

select * from final
