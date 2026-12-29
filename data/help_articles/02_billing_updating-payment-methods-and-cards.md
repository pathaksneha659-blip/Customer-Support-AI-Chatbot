---
title: "Updating Payment Methods and Credit Cards"
url: "https://help.acmesaas.example.com/articles/billing/updating-payment-methods-and-cards"
category: "billing"
updated_at: "2026-11-20"
---

# Updating Payment Methods and Credit Cards

## Supported Payment Methods

AcmeSaaS accepts major credit and debit cards (Visa, Mastercard, American Express), ACH direct debit for US-based Enterprise accounts, and SEPA direct debit for Eurozone customers. Prepaid cards and cryptocurrency are not supported.

## Adding or Replacing a Card

1. Sign in as a **Workspace Owner** or **Billing Admin**.
2. Go to **Settings > Billing > Payment Methods**.
3. Click **Add Payment Method**, enter your card details, and click **Save**.
4. Select **Make Default** on the newly added card so future renewals charge it automatically.

## Handling Failed Payments

If a scheduled charge fails, AcmeSaaS retries the card up to three times over 10 days (Day 1, Day 4, and Day 9). During this grace period, your workspace remains active.

### Resolving a Past-Due Balance
Update your default card and click **Retry Payment Now** on the Billing banner. If all retries fail after 10 days, the workspace enters read-only mode until the balance is settled.
