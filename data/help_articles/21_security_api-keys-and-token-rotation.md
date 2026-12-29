---
title: "Managing API Keys and Token Rotation"
url: "https://help.acmesaas.example.com/articles/security/api-keys-and-token-rotation"
category: "security"
updated_at: "2026-11-11"
---

# Managing API Keys and Token Rotation

## Creating an API Key

1. Navigate to **Settings > Developer > API Keys**.
2. Click **Create API Key**, give it a descriptive name, and select the minimum required scopes (`read`, `write`, or `admin`).
3. Copy the key immediately—for security, AcmeSaaS displays the full secret only once.

## Best Practices for Key Security

- Never commit API keys to Git repositories or expose them in client-side browser code.
- Store keys in environment variables or a secrets manager (AWS Secrets Manager, HashiCorp Vault).
- Set an expiration date (30, 90, or 365 days) when generating production keys.

## Zero-Downtime Key Rotation

You can hold up to **5 active API keys** per workspace. To rotate a key without downtime, create a new key, update your application's environment configuration, verify traffic on the new key, and then revoke the old key.
