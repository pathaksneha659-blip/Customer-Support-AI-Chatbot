---
title: "Configuring SAML 2.0 Single Sign-On (SSO)"
url: "https://help.acmesaas.example.com/articles/security/configuring-saml-single-sign-on"
category: "security"
updated_at: "2026-11-14"
---

# Configuring SAML 2.0 Single Sign-On (SSO)

## Prerequisites

SAML 2.0 SSO is available on **Growth** and **Enterprise** plans. You must be a Workspace Owner and have administrative access to your Identity Provider (Okta, Microsoft Entra ID, Google Workspace, or OneLogin).

## Setup Instructions

1. Go to **Settings > Security > Single Sign-On**.
2. Copy the **ACS URL** and **Entity ID** provided by AcmeSaaS.
3. Create a new SAML 2.0 application in your IdP and paste those values.
4. Map the `email`, `first_name`, and `last_name` attributes.
5. Upload your IdP's **Metadata XML** (or paste the SSO URL and X.509 certificate) back into AcmeSaaS.
6. Click **Test SSO Connection** before toggling **Enforce SSO**.

## Bypassing SSO in an Emergency

Workspace Owners retain a fallback **Owner Recovery Link** that allows password + 2FA login if your IdP experiences an outage.
