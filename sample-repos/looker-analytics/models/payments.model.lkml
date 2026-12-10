connection: "bq_analytics"
label: "Payments"

include: "/views/payments.view.lkml"

explore: payments {
  label: "Payment attempts"
}
