---
title: "Salesforce CRM Integration and Field Mapping"
url: "https://help.acmesaas.example.com/articles/integrations/salesforce-crm-sync-guide"
category: "integrations"
updated_at: "2026-11-09"
---

# Salesforce CRM Integration and Field Mapping

## Overview

The Salesforce integration syncs AcmeSaaS workspace usage, subscription tier, and contact records with Salesforce Accounts and Contacts every **15 minutes**.

## Requirements

- AcmeSaaS **Growth** or **Enterprise** plan.
- Salesforce Enterprise Edition (or higher) with API access enabled.

## Connecting Salesforce

1. Open **Settings > Integrations > Salesforce**.
2. Click **Connect Salesforce** and sign in with a Salesforce System Administrator account.
3. Map AcmeSaaS fields (such as `plan_tier`, `active_seats`, `mrr`) to your corresponding Salesforce Account fields.
4. Choose the sync direction (**One-way to Salesforce** or **Bi-directional** for contacts).

## Handling Sync Errors

API limit errors or validation rule failures appear in **Settings > Integrations > Salesforce > Sync Logs**. Fix the field validation in Salesforce and click **Re-sync Failed Records**.
