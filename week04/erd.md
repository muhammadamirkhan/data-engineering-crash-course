# Week 04 ERD: e-commerce star schema (schema `dw`)

GitHub renders this diagram directly. `PK` = primary key, `FK` = foreign key, `UK` = unique (natural) key.

```mermaid
erDiagram
    dim_date ||--o{ fact_order_line : "date_key"
    dim_customer ||--o{ fact_order_line : "customer_key"
    dim_product ||--o{ fact_order_line : "product_key"
    fact_order_line }o--|| fact_order : "rolls up to (view)"
    fact_order ||--o{ bridge_order_promotion : "order_id"
    dim_promotion ||--o{ bridge_order_promotion : "promotion_key"

    fact_order_line {
        bigint order_line_key PK "surrogate key"
        int order_id UK "natural key, part 1"
        int line_number UK "natural key, part 2"
        int date_key FK
        int customer_key FK "version valid on the order date"
        int product_key FK
        text order_status "degenerate dimension"
        int quantity
        numeric unit_price
        numeric discount_amount
        numeric line_amount
    }

    fact_order {
        int order_id "unique, one row per order"
        int date_key
        int customer_key
        text order_status
        int line_count
        int total_quantity
        numeric order_total
    }

    bridge_order_promotion {
        int order_id PK
        int promotion_key PK,FK
        numeric allocation_weight "1 / promotions on the order"
    }

    dim_date {
        int date_key PK "yyyymmdd"
        date full_date UK
        int year
        int quarter
        int month
        text month_name
        int day_of_month
        text day_name
        boolean is_weekend
    }

    dim_customer {
        int customer_key PK "surrogate key, one per version"
        int customer_id "natural key"
        text customer_name "SCD2 tracked"
        text email
        text region "SCD2 tracked"
        date valid_from
        date valid_to
        boolean is_current
    }

    dim_product {
        int product_key PK "surrogate key"
        int product_id UK "natural key"
        text product_name
        text category
        numeric list_price
    }

    dim_promotion {
        int promotion_key PK "surrogate key"
        int promotion_id UK "natural key"
        text promotion_code
        text promotion_name
    }
```

Every dimension also has an "unknown" member with key `-1`. A fact row whose dimension can't be found points there instead of being dropped.
