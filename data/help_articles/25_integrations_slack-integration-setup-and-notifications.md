---
title: "Setting Up the Slack Integration"
url: "https://help.acmesaas.example.com/articles/integrations/slack-integration-setup-and-notifications"
category: "integrations"
updated_at: "2026-11-13"
---

# Setting Up the Slack Integration

## Overview

Connect AcmeSaaS to Slack to receive real-time alerts for new support tickets, billing notifications, and system incidents directly in your team channels.

## Connecting Your Slack Workspace

1. Go to **Settings > Integrations > Slack**.
2. Click **Add to Slack** and authorize the AcmeSaaS app in your Slack workspace.
3. Choose a default notification channel (for example, `#ops-alerts`).

## Configuring Channel Routing

You can route specific event types to different channels:
- **Billing events** -> `#finance-notifications`
- **Security alerts** -> `#secops`
- **High-priority tickets** -> `#support-escalations`

## Troubleshooting Missing Notifications

If messages stop appearing in a private Slack channel, verify that you have invited the `@AcmeSaaS` bot to that channel using `/invite @AcmeSaaS`.
