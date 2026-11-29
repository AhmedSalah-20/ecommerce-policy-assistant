---
doc_id: payment_policy
title: Payment Policy
version: 1.0
last_updated: 2026-11-29
language: en
---

# Payment Policy

> **Fictional document.** Written for an academic project. It is not the policy of any real company.

## Scope

This policy explains how customers pay for their orders, how payments are confirmed, and what happens when a payment fails. All prices are shown and charged in Brazilian reais (BRL). Money returned to the customer is covered by the Refund Policy, and the cancellation of unpaid orders by the Cancellation Policy.

## Accepted payment methods

The marketplace accepts four payment methods: credit card, boleto, voucher and debit card. No other method is accepted, such as cash on delivery or personal checks.

## Credit card and installments

A credit card payment can be split into installments, up to 12 installments. Each installment must be at least R$ 10. The marketplace does not add interest to installments, but the card issuer may charge its own fees, and the marketplace does not control them. The card is charged for the first installment when the order is placed, and the other installments appear on the following monthly statements.

## Boleto

A boleto is a bank slip that the customer pays at a bank, a lottery agent or in a banking application. The boleto is valid for 3 days after the order is placed. If it is not paid within these 3 days, the order is canceled automatically. A boleto payment is confirmed within 2 business days after the customer pays it. Boleto payments are not split into installments.

## Debit card

A debit card payment is taken immediately from the customer's account, in a single payment. Debit card payments are not split into installments.

## Vouchers

A voucher is credit held in the customer account. It can come from a promotion or from a refund, as explained in the Refund Policy. A voucher is valid for 12 months from the day it is issued. It can be used only on the marketplace and cannot be exchanged for cash.

## Combining payment methods

An order can be paid with more than one payment. A voucher can be combined with one other payment method, and the voucher is used first. The remaining amount is paid with a credit card, a boleto or a debit card. Each payment is recorded separately for the order. When the order is refunded, each payment is returned through its own method.

## Payment confirmation and order status

The order status follows the payment:

- `created`: the order is placed and the payment is not yet confirmed.
- `approved`: the payment is confirmed. Credit card and debit card payments are usually approved within minutes.
- `invoiced`: the invoice is issued, and the customer receives it by e-mail.
- `processing`: the seller prepares the package.

The order is shipped only after the payment is confirmed.

## Payment failures

If a card payment is declined, for example because of insufficient funds, the order stays `created`. The customer has 3 days to try again or to choose another payment method. If no payment is confirmed within these 3 days, the order is canceled automatically and nothing is charged. The same 3-day limit applies to an unpaid boleto.

A customer who sees a duplicate charge must contact customer support. The extra amount is refunded within 10 business days.

## Payment security

Payments are processed by a certified payment provider. The marketplace does not store full card numbers. Customer support never asks for a card number, a password or a security code by e-mail, phone or chat. The marketplace may cancel an order it suspects to be fraudulent, as explained in the Cancellation Policy.
