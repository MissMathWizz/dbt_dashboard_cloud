with source as (

    select * from {{ ref('psedu_accountin') }}

),

cleaned as (

    select
        -- parse both date formats: MM/DD/YY (8 chars) and MM/DD/YYYY (10 chars)
        case
            when "date" is null or trim("date") = '' then null
            when length(trim("date")) <= 8
                then strptime(trim("date"), '%m/%d/%y')
            else
                strptime(trim("date"), '%m/%d/%Y')
        end                                                         as transaction_date,

        row_number() over (order by "date", "Store", "price")       as transaction_id,

        nullif(trim("Item"),             '')                         as item_name,
        nullif(trim("Category"),         '')                         as sub_category,
        upper(trim(nullif(trim("Cat"),   '')))                       as category,

        try_cast(nullif(trim("price"),            '') as double)     as price,
        try_cast(nullif(trim("quantity - kg"),     '') as double)    as quantity_kg,
        try_cast(nullif(trim("Tip"),              '') as double)     as tip,

        trim(nullif(trim("Card"),  ''))                              as payment_method,
        trim(nullif(trim("Store"), ''))                              as store,
        nullif(trim("Note - only FYI"), '')                         as note

    from source
    where nullif(trim("price"), '') is not null   -- drop blank/filler rows

),

final as (

    select
        transaction_id,
        transaction_date,
        date_trunc('month', transaction_date)                       as month_start,
        date_trunc('week',  transaction_date)                       as week_start,

        item_name,
        sub_category,
        category,

        price,
        quantity_kg,
        coalesce(tip, 0)                                            as tip,
        coalesce(price, 0) + coalesce(tip, 0)                       as total_amount,

        payment_method,
        store,
        note

    from cleaned
    where transaction_date is not null  -- drop rows with unparseable dates

)

select * from final
