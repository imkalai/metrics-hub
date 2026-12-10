view: loans {
  sql_table_name: `prj-treasury.finance.fct_loans` ;;

  dimension: loan_id {
    primary_key: yes
    type: string
    sql: ${TABLE}.loan_id ;;
  }

  dimension: outstanding_principal_gbp {
    type: number
    hidden: yes
    sql: ${TABLE}.outstanding_principal_gbp ;;
  }

  measure: loan_book_balance {
    label: "Loan Book Balance"
    description: "Outstanding principal across all live loans, month-end snapshot."
    type: sum
    sql: ${outstanding_principal_gbp} ;;
    value_format_name: gbp_0
    tags: ["kpi", "finance"]
  }
}
