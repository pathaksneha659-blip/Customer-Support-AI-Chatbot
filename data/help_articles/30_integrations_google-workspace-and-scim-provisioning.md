---
title: "SCIM User Provisioning with Okta and Entra ID"
url: "https://help.acmesaas.example.com/articles/integrations/google-workspace-and-scim-provisioning"
category: "integrations"
updated_at: "2026-11-18"
---

# SCIM User Provisioning with Okta and Entra ID

## Overview

SCIM 2.0 (System for Cross-domain Identity Management) automates user onboarding and offboarding between your identity provider (Okta, Microsoft Entra ID) and AcmeSaaS.

## Availability

SCIM provisioning is available exclusively on the **Enterprise** plan and requires SAML SSO to be configured first.

## Generating a SCIM Bearer Token

1. Navigate to **Settings > Security > Provisioning (SCIM)**.
2. Click **Enable SCIM** to generate your **SCIM Base URL** and **Bearer Token**.
3. Paste both into your IdP's SCIM provisioning settings.

## Supported Operations

- **Create Users**: Automatically provisions a paid seat when a user is assigned to the AcmeSaaS app in your IdP.
- **Update Attributes**: Syncs name and role changes.
- **Deactivate Users**: Immediately revokes active sessions and frees the user's seat when they are unassigned or deactivated in your IdP.
