connection: "bq_finance"
label: "Finance"

include: "/views/loans.view.lkml"

explore: loans {
  label: "Loan book"
}
