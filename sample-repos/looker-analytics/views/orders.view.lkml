view: orders {
  sql_table_name: `prj-sales.analytics.orders_daily` ;;

  dimension: order_id {
    primary_key: yes
    type: string
    sql: ${TABLE}.order_id ;;
  }

  dimension: customer_id {
    type: string
    sql: ${TABLE}.customer_id ;;
  }

  dimension: status {
    type: string
    sql: ${TABLE}.status ;;
  }

  dimension_group: order {
    type: time
    timeframes: [date, week, month, quarter, year]
    sql: ${TABLE}.order_ts ;;
  }

  dimension: net_amount_gbp {
    type: number
    hidden: yes
    sql: ${TABLE}.net_amount_gbp ;;
  }

  dimension: cost_gbp {
    type: number
    hidden: yes
    sql: ${TABLE}.cost_gbp ;;
  }

  measure: count {
    type: count
    drill_fields: [order_id, status]
  }

  measure: order_count {
    label: "Orders"
    description: "Distinct orders placed, all statuses."
    type: count_distinct
    sql: ${order_id} ;;
    group_label: "Volume"
    tags: ["kpi"]
  }

  measure: total_net_revenue {
    label: "Net Revenue"
    description: "Order value after discounts, excluding cancelled orders. Includes VAT."
    type: sum
    sql: ${net_amount_gbp} ;;
    filters: [status: "-cancelled"]
    value_format_name: gbp_0
    group_label: "Revenue"
    tags: ["kpi", "finance"]
  }

  measure: average_order_value {
    label: "Average Order Value"
    description: "Net revenue divided by orders."
    type: number
    sql: ${total_net_revenue} / NULLIF(${order_count}, 0) ;;
    value_format_name: gbp
    group_label: "Revenue"
    tags: ["kpi"]
  }

  measure: total_cost {
    type: sum
    hidden: yes
    sql: ${cost_gbp} ;;
    filters: [status: "-cancelled"]
  }

  measure: gross_margin_pct {
    label: "Gross Margin %"
    description: "1 minus cost over net revenue, excluding cancelled orders."
    type: number
    sql: 1 - ${total_cost} / NULLIF(${total_net_revenue}, 0) ;;
    value_format_name: percent_1
    group_label: "Revenue"
    tags: ["kpi", "finance"]
  }

  measure: total_amount {
    type: sum
    sql: ${TABLE}.amount ;;
  }
}
