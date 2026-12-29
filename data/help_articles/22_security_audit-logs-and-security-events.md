---
title: "Audit Logs and Security Event Monitoring"
url: "https://help.acmesaas.example.com/articles/security/audit-logs-and-security-events"
category: "security"
updated_at: "2026-11-06"
---

# Audit Logs and Security Event Monitoring

## What Audit Logs Capture

Available on **Enterprise** plans, Audit Logs record immutable security and administrative events, including:

- User logins, failed login attempts, and 2FA changes
- Role updates and member invitations/removals
- API key creation and revocation
- Billing plan changes and invoice downloads
- Data exports and integration webhook updates

## Viewing and Filtering Logs

Go to **Settings > Security > Audit Logs**. You can filter events by actor email, event type, IP address, and date range.

## Exporting and SIEM Streaming

Audit logs are retained in the dashboard for **365 days**. You can export filtered logs as CSV/JSON or configure real-time streaming to Datadog, Splunk, or an S3 bucket via **Settings > Security > Log Streaming**.
