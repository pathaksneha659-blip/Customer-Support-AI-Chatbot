---
title: "Automating Workflows with Zapier and Make"
url: "https://help.acmesaas.example.com/articles/integrations/zapier-and-make-automation-workflows"
category: "integrations"
updated_at: "2026-11-03"
---

# Automating Workflows with Zapier and Make

## Overview

Use Zapier or Make (formerly Integromat) to connect AcmeSaaS with 5,000+ apps—such as Google Sheets, Notion, HubSpot, and Jira—without writing custom webhook code.

## Authenticating with Zapier

1. In Zapier, search for the **AcmeSaaS** app and select a trigger or action.
2. When prompted to connect an account, paste an AcmeSaaS **API Key** with `read` and `write` scopes.

## Popular Triggers and Actions

- **Triggers**: New Member Added, Invoice Paid, Subscription Canceled, New Support Ticket.
- **Actions**: Create User Invitation, Update Workspace Metadata, Add Internal Ticket Note.

## Rate Limits

Zapier and Make requests count toward your workspace's standard API rate limit. Polling triggers check for new items every 1 to 15 minutes depending on your Zapier plan; instant triggers use webhooks behind the scenes.
