view: customers {
  sql_table_name: `prj-cust.core.dim_customer` ;;

  dimension: customer_id {
    primary_key: yes
    type: string
    sql: ${TABLE}.customer_id ;;
  }

  dimension: segment {
    type: string
    sql: ${TABLE}.segment ;;
  }

  dimension_group: last_txn {
    type: time
    timeframes: [date, month]
    sql: ${TABLE}.last_txn_date ;;
  }

  dimension: is_open_at_period_start {
    type: yesno
    hidden: yes
    sql: ${TABLE}.opened_at < DATE_TRUNC(CURRENT_DATE(), QUARTER) ;;
  }

  measure: active_customers_90d {
    label: "Active Customers"
    description: "Customers with at least one transaction in the last 90 days."
    type: count_distinct
    sql: ${customer_id} ;;
    filters: [last_txn_date: "90 days"]
    group_label: "Customer base"
    tags: ["kpi"]
  }

  measure: opening_customers {
    type: count_distinct
    hidden: yes
    sql: ${customer_id} ;;
    filters: [is_open_at_period_start: "yes"]
  }

  measure: churn_rate_90d {
    label: "Churn Rate (90 days)"
    description: "Share of customers open at the start of the quarter with no transaction in 90 days."
    type: number
    sql: 1 - ${active_customers_90d} / NULLIF(${opening_customers}, 0) ;;
    value_format_name: percent_1
    group_label: "Customer base"
    tags: ["kpi"]
  }
}
