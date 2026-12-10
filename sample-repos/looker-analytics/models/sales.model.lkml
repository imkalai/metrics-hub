connection: "bq_analytics"
label: "Sales"

include: "/views/orders.view.lkml"
include: "/views/customers.view.lkml"

explore: orders {
  label: "Orders"
  description: "Orders with customer attributes"
  join: customers {
    sql_on: ${orders.customer_id} = ${customers.customer_id} ;;
    relationship: many_to_one
    type: left_outer
  }
}

explore: customers {
  label: "Customer 360"
}
