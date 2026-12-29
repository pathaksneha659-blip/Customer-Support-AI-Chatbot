---
title: "Session Management and IP Allowlisting"
url: "https://help.acmesaas.example.com/articles/security/session-management-and-ip-allowlisting"
category: "security"
updated_at: "2026-10-28"
---

# Session Management and IP Allowlisting

## Managing Active Sessions

Users can view all active browser and mobile sessions under **Account Settings > Security > Active Sessions**, including device type, approximate location, and last active timestamp. Click **Revoke Session** or **Sign Out All Devices** to invalidate refresh tokens immediately.

## Workspace Session Timeouts

Admins on Growth and Enterprise plans can set an idle session timeout between **1 hour** and **30 days** (default is 14 days).

## IP Allowlisting (Enterprise)

Enterprise workspaces can restrict dashboard and API access to specific corporate VPN or office CIDR ranges:

1. Go to **Settings > Security > Network Access**.
2. Add one or more IPv4 CIDR blocks (e.g., `203.0.113.0/24`).
3. Ensure your current IP is included before enabling enforcement so you do not lock yourself out.
