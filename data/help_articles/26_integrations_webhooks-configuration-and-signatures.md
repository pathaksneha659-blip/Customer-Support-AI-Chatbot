---
title: "Configuring Webhooks and Verifying Signatures"
url: "https://help.acmesaas.example.com/articles/integrations/webhooks-configuration-and-signatures"
category: "integrations"
updated_at: "2026-11-20"
---

# Configuring Webhooks and Verifying Signatures

## Creating a Webhook Endpoint

1. Navigate to **Settings > Developer > Webhooks**.
2. Click **Add Endpoint** and enter your HTTPS URL (HTTP endpoints are rejected in production).
3. Select the events you want to subscribe to (e.g., `invoice.paid`, `member.added`, `ticket.created`).

## Verifying Webhook Signatures

Every webhook request includes an `X-Acme-Signature` header containing an **HMAC-SHA256** hex digest of the raw request body, signed with your endpoint's signing secret. Always verify this signature using a constant-time comparison before processing the payload.

## Retries and Delivery Logs

If your endpoint does not return a `2xx` status code within **10 seconds**, AcmeSaaS retries delivery with exponential backoff up to **8 times** over 24 hours. Failed deliveries can be inspected and manually replayed from the Webhook Logs tab.
