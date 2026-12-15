"""Phase 15 fresh challenge set: policy rules that ask for a number ("how many ...") versus data questions
with the same surface words. Written before the router was retrained; never used for training."""

SQL = [
    "How many orders were paid in 12 installments?",
    "How many orders had more than 10 installments?",
    "How many orders were delivered within 7 days of purchase?",
    "What is the number of sellers in each state?",
    "How many boleto payments are there in the data?",
    "What is the highest number of installments used in any payment?",
    "How many reviews were left in 2017?",
    "How many different payment methods appear in the data?",
    "On average, how many days pass between order approval and shipment to the carrier?",
    "How many orders were delivered in under 5 days?",
]
POLICY = [
    "How many business days does support need to answer an e-mail?",
    "How many days do I have to report a package that is marked delivered but never arrived?",
    "What is the minimum amount of each installment?",
    "How many hours does support take to confirm a cancellation request?",
    "How many months is a voucher valid?",
    "How many days does the seller have to ship after the order is approved?",
    "How many business days does a seller get to answer a dispute?",
    "After a return is authorized, how many days do I have to ship the item back?",
    "How many payment methods are accepted at checkout?",
    "How many days do I have to pay a boleto?",
    "What is the maximum number of days for a refund to be completed?",
    "How many times will the carrier try to deliver my package?",
    "How many business days does a supervisor have to answer an escalated case?",
    "Up to how many installments can a credit card purchase be split into?",
]
BOTH = [
    "How many orders used 12 installments, and what is the installment limit?",
    "How many orders were delivered late, and how many days do I have to contact support about it?",
    "How many orders are paid by voucher, and how many months is a voucher valid?",
    "How many boleto orders exist, and how many days is a boleto valid for?",
    "How many orders are in shipped status, and how many delivery attempts does the carrier make?",
    "How many 1-star reviews are there, and how many business days does an escalated case take?",
]
