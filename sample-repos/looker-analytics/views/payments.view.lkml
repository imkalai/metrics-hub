view: payments {
  sql_table_name: `prj-pay.core.fct_payment_attempts` ;;

  dimension: attempt_id {
    primary_key: yes
    type: string
    sql: ${TABLE}.attempt_id ;;
  }

  dimension: status {
    type: string
    sql: ${TABLE}.status ;;
  }

  dimension: is_retry {
    type: yesno
    sql: ${TABLE}.is_retry ;;
  }

  measure: payment_attempts {
    label: "Payment Attempts"
    type: count_distinct
    sql: ${attempt_id} ;;
  }

  measure: failed_attempts {
    type: count_distinct
    hidden: yes
    sql: ${attempt_id} ;;
    filters: [status: "FAILED"]
  }

  measure: payment_failure_rate {
    label: "Payment Failure Rate"
    description: "Failed attempts over all attempts, retries included."
    type: number
    sql: ${failed_attempts} / NULLIF(${payment_attempts}, 0) ;;
    value_format_name: percent_2
    tags: ["kpi"]
  }
}
