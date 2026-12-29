"""Generate 30 realistic SaaS help-center articles in Markdown with YAML frontmatter.

Covers five categories (6 articles each):
- billing
- refunds
- accounts
- security
- integrations

Usage:
    python scripts/generate_sample_articles.py
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ArticleSpec:
    slug: str
    title: str
    category: str
    updated_at: str
    body: str


BASE_URL = "https://help.acmesaas.example.com/articles"


ARTICLES: list[ArticleSpec] = [
    # -------------------------------------------------------------------------
    # BILLING (6 articles)
    # -------------------------------------------------------------------------
    ArticleSpec(
        slug="understanding-your-monthly-invoice",
        title="Understanding Your Monthly Invoice",
        category="billing",
        updated_at="2026-11-15",
        body="""## Overview

AcmeSaaS generates invoices automatically on the first day of each billing cycle. Your invoice summarizes base subscription seats, metered usage overages, applicable taxes, and any account credits applied during the period.

## Invoice Line Items

### Base Subscription Plan
Your base plan covers the number of active seats selected for your workspace (Starter, Growth, or Enterprise). Seat changes made mid-cycle are prorated to the exact day.

### Metered Usage and Overages
API calls and storage beyond your plan's included allowance are billed in arrears at the end of the cycle. You can view daily consumption under **Settings > Billing > Usage**.

### Taxes and VAT
Sales tax, GST, or VAT is calculated based on the billing address on file. If your organization is tax-exempt, upload your exemption certificate or valid VAT ID before the next renewal date.

## Downloading PDF Invoices

1. Navigate to **Settings > Billing > Invoices**.
2. Locate the billing period you need.
3. Click **Download PDF** to save a copy for your accounting team.

## Common Questions

### Why is my first invoice higher than expected?
If you upgraded mid-cycle or added seats after your initial signup, your first full invoice includes both the upcoming cycle and prorated charges from the previous period.
""",
    ),
    ArticleSpec(
        slug="updating-payment-methods-and-cards",
        title="Updating Payment Methods and Credit Cards",
        category="billing",
        updated_at="2026-11-20",
        body="""## Supported Payment Methods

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
""",
    ),
    ArticleSpec(
        slug="upgrading-or-downgrading-your-plan",
        title="Upgrading or Downgrading Your Subscription Plan",
        category="billing",
        updated_at="2026-10-30",
        body="""## Plan Tiers at a Glance

- **Starter**: Up to 5 seats, 10,000 API requests/month, email support.
- **Growth**: Up to 50 seats, 250,000 API requests/month, priority support, SAML SSO.
- **Enterprise**: Unlimited seats, custom API quotas, dedicated SLA, audit logs.

## Upgrading Your Plan

Upgrades take effect immediately. You are charged a prorated amount for the remainder of the current billing cycle based on the price difference between your old and new plans.

1. Open **Settings > Billing > Plan**.
2. Click **Change Plan** and select the higher tier.
3. Review the prorated charge preview and confirm.

## Downgrading Your Plan

Downgrades take effect at the **end of your current billing cycle**. You retain access to your current tier's features until the renewal date.

### Feature Limits Before Downgrading
Before downgrading from Growth to Starter, ensure your active seats do not exceed 5 and that any SAML SSO configuration is disabled, or the downgrade will be blocked at renewal.
""",
    ),
    ArticleSpec(
        slug="seat-proration-and-user-licensing",
        title="Seat Proration and User Licensing",
        category="billing",
        updated_at="2026-11-02",
        body="""## How Seat Billing Works

Every active member in your workspace consumes one paid seat. Invited users who have not yet accepted their invitation do not consume a seat until they complete signup.

## Adding Seats Mid-Cycle

When you add a new member mid-cycle, AcmeSaaS calculates a prorated charge for the remaining days in the current billing period. That prorated amount is either billed immediately (for amounts over $10) or added to your next monthly invoice.

## Removing Seats

Deactivating a member frees up their seat immediately for another user to claim. If you reduce your total paid seat count, the reduction takes effect at your next renewal date, and no partial-month credit is issued for unused seats unless covered by an Enterprise agreement.

## Viewer and Guest Roles

Free **Viewer** accounts are available on Growth and Enterprise plans (up to 10 viewers on Growth, unlimited on Enterprise) and do not count toward your paid seat limit.
""",
    ),
    ArticleSpec(
        slug="annual-vs-monthly-billing-cycles",
        title="Switching Between Annual and Monthly Billing",
        category="billing",
        updated_at="2026-10-18",
        body="""## Annual Billing Discount

Switching from monthly to annual billing saves **20%** compared to paying month-to-month. Annual plans are billed upfront for a 12-month term.

## Switching from Monthly to Annual

1. Go to **Settings > Billing > Plan**.
2. Toggle the billing interval from **Monthly** to **Annual**.
3. Confirm the annual charge. Any unused portion of your current monthly cycle is automatically credited toward your first annual invoice.

## Switching from Annual to Monthly

You can schedule a switch from annual to monthly billing at any time, and the change will take effect when your current 12-month term expires. Annual subscriptions do not convert to monthly mid-term.

## Renewal Reminders

AcmeSaaS sends an email reminder to all Billing Admins **30 days** and **7 days** before an annual subscription automatically renews.
""",
    ),
    ArticleSpec(
        slug="tax-exemption-vat-and-w9-forms",
        title="Tax Exemption, VAT IDs, and W-9 Forms",
        category="billing",
        updated_at="2026-11-10",
        body="""## Adding a VAT or GST Number

Businesses registered in the EU, UK, Australia, or Canada can enter their VAT/GST registration number under **Settings > Billing > Billing Details**. Once validated, reverse-charge rules apply to future invoices where eligible.

## US Nonprofit and Educational Tax Exemption

If your organization is tax-exempt in the United States:

1. Obtain your state-specific tax exemption certificate (PDF).
2. Submit the certificate via **Settings > Billing > Tax Documents** or email it to `billing@acmesaas.example.com`.
3. Our billing team verifies documents within **2 business days**.

## Downloading AcmeSaaS's W-9 Form

You can download our signed IRS Form W-9 directly from **Settings > Billing > Compliance Documents**. Note that tax exemptions apply to future invoices and are not retroactively applied to already-paid invoices unless required by law.
""",
    ),
    # -------------------------------------------------------------------------
    # REFUNDS (6 articles)
    # -------------------------------------------------------------------------
    ArticleSpec(
        slug="refund-policy-and-eligibility",
        title="Refund Policy and Eligibility Guidelines",
        category="refunds",
        updated_at="2026-11-22",
        body="""## Standard Refund Window

AcmeSaaS offers a **14-day money-back guarantee** on initial annual subscriptions and first-time plan upgrades. Monthly subscription renewals are generally non-refundable once the billing cycle has started.

## Eligible Refund Scenarios

- **First-time annual purchase**: Full refund if requested within 14 calendar days of the initial charge.
- **Accidental duplicate charge**: Full refund for verified duplicate transactions at any time.
- **Billing error**: Full or partial refund if an overcharge resulted from a platform bug or incorrect tax calculation.

## Non-Refundable Items

- Partial months after canceling a monthly plan.
- Metered API or storage overages already consumed.
- Unused seats removed mid-cycle on self-serve plans.

## How Refunds Are Issued

Approved refunds are always returned to the **original payment method**. We cannot issue refunds to a different card or via check.
""",
    ),
    ArticleSpec(
        slug="how-to-request-a-refund",
        title="How to Request a Refund",
        category="refunds",
        updated_at="2026-11-18",
        body="""## Before You Submit a Request

Ensure you are signed in as a **Workspace Owner** or **Billing Admin** and have your **Invoice ID** (for example, `INV-2026-00482`) ready.

## Step-by-Step Request Process

1. Navigate to **Settings > Billing > Invoices**.
2. Click the three-dot menu next to the invoice in question and select **Request Refund**.
3. Choose a reason from the dropdown and provide a brief explanation.
4. Submit the form to generate a support ticket automatically.

## Review Timeline

Our billing specialists review refund requests within **1 to 2 business days**. You will receive an email confirmation once the request is approved or if additional information is needed.

## Escalating Urgent Billing Issues

For unauthorized charges or duplicate invoices exceeding $1,000, reply directly to your ticket confirmation email with `URGENT` in the subject line for same-day review.
""",
    ),
    ArticleSpec(
        slug="refund-processing-times-and-bank-delays",
        title="Refund Processing Times and Bank Delays",
        category="refunds",
        updated_at="2026-10-25",
        body="""## Standard Processing Windows

Once AcmeSaaS approves and initiates a refund, funds typically appear on your statement within:

- **Credit/Debit Cards**: 5 to 10 business days.
- **ACH Direct Debit**: 3 to 5 business days.
- **SEPA Direct Debit**: 5 to 7 business days.

## Why Isn't My Refund Showing Up Yet?

Banks and card issuers process credits on their own settlement schedules. In some cases, a card refund appears as a reversal of the original pending charge rather than a separate credit line item.

## Checking Refund Status

Go to **Settings > Billing > Invoices**. Refunded invoices display a **Refunded** or **Partially Refunded** badge along with the transaction reference number (ARN) you can share with your bank if 10 business days have passed.
""",
    ),
    ArticleSpec(
        slug="disputing-unrecognized-charges-and-chargebacks",
        title="Disputing Unrecognized Charges and Chargebacks",
        category="refunds",
        updated_at="2026-11-05",
        body="""## Identifying an AcmeSaaS Charge

Charges from AcmeSaaS appear on bank statements as `ACMESAAS*SUBSCRIPTION` or `ACMESAAS.COM`. Before opening a bank dispute, check whether another team member in your company created a workspace using a corporate card.

## Contact Us Before Filing a Chargeback

Filing a chargeback with your card issuer automatically freezes the associated AcmeSaaS workspace to prevent further unauthorized activity and incurs a $15 dispute processing delay. Contacting support first is faster:

1. Email `billing@acmesaas.example.com` with the charge date, amount, and last 4 digits of the card.
2. Our team locates the workspace within 24 hours and issues a direct refund if the charge was unauthorized.

## Resolving an Active Chargeback

If you already filed a dispute by mistake, ask your bank to withdraw the chargeback and send us the withdrawal confirmation letter so we can restore your workspace.
""",
    ),
    ArticleSpec(
        slug="canceling-your-subscription-and-final-billing",
        title="Canceling Your Subscription and Final Billing",
        category="refunds",
        updated_at="2026-11-12",
        body="""## How to Cancel Your Plan

1. Sign in as the **Workspace Owner**.
2. Go to **Settings > Billing > Plan**.
3. Click **Cancel Subscription** at the bottom of the page.
4. Complete the brief cancellation confirmation prompt.

## What Happens After Cancellation

Your workspace remains fully accessible until the end of your current paid billing period. No further renewal charges will be made.

## Data Retention After Cancellation

After your paid period ends, your workspace enters a **30-day archive state** during which you can export data or reactivate your subscription. After 30 days, all workspace data is permanently scheduled for deletion.

## Refunds Upon Cancellation

Canceling a monthly subscription stops future billing but does not generate a prorated refund for the remaining days of the active month. Annual plans canceled within 14 days of initial purchase remain eligible for a full refund.
""",
    ),
    ArticleSpec(
        slug="credits-vs-refunds-for-downgrades",
        title="Account Credits vs. Refunds for Mid-Cycle Changes",
        category="refunds",
        updated_at="2026-10-14",
        body="""## When Account Credits Are Issued

If you are on an Enterprise contract with custom mid-term seat adjustments, or if you receive a service-level agreement (SLA) credit for verified downtime, AcmeSaaS applies an **account credit** to your workspace balance rather than issuing a card refund.

## How Account Credits Work

- Credits are automatically applied to your next invoice before your default payment method is charged.
- Credits do not expire as long as your workspace remains active.
- Credits cannot be transferred between separate workspaces or redeemed for cash.

## Viewing Your Credit Balance

Check your available credit balance under **Settings > Billing > Overview**. Any applied credits appear as a negative line item on your PDF invoice.
""",
    ),
    # -------------------------------------------------------------------------
    # ACCOUNTS (6 articles)
    # -------------------------------------------------------------------------
    ArticleSpec(
        slug="creating-and-verifying-your-account",
        title="Creating and Verifying Your AcmeSaaS Account",
        category="accounts",
        updated_at="2026-11-01",
        body="""## Signing Up

You can create an AcmeSaaS account using your work email address and a password, or by signing in with Google or Microsoft SSO.

## Email Verification

After registering, we send a 6-digit verification code and a confirmation link to your email address. The link expires after **24 hours**.

### Didn't Receive the Verification Email?
1. Check your spam, junk, or promotions folder.
2. Ensure emails from `no-reply@acmesaas.example.com` are not blocked by your corporate mail filter.
3. Click **Resend Verification Email** on the login screen.

## Joining an Existing Workspace

If your company already uses AcmeSaaS, ask a Workspace Admin to send you an invitation link rather than creating a separate standalone workspace.
""",
    ),
    ArticleSpec(
        slug="resetting-your-password-and-unlocking-account",
        title="Resetting Your Password and Unlocking Your Account",
        category="accounts",
        updated_at="2026-11-08",
        body="""## Password Reset Steps

1. Go to the AcmeSaaS sign-in page and click **Forgot Password?**.
2. Enter the email address associated with your account.
3. Open the reset link sent to your inbox (valid for **30 minutes**) and choose a new password.

## Password Requirements

Passwords must be at least **12 characters** long and include at least one uppercase letter, one lowercase letter, one number, and one special character.

## Account Lockouts

For your protection, accounts are temporarily locked for **15 minutes** after 5 consecutive failed login attempts. You can either wait 15 minutes or complete a password reset immediately to regain access.

## SSO-Managed Accounts

If your organization enforces SAML SSO, password resets must be performed through your identity provider (such as Okta or Azure AD) rather than AcmeSaaS.
""",
    ),
    ArticleSpec(
        slug="managing-workspace-roles-and-permissions",
        title="Managing Workspace Roles and Permissions",
        category="accounts",
        updated_at="2026-11-19",
        body="""## Available Workspace Roles

- **Workspace Owner**: Full control over billing, security settings, SSO, member management, and workspace deletion. Each workspace must have at least one Owner.
- **Admin**: Can invite/remove members, manage integrations, and configure project settings, but cannot delete the workspace or transfer ownership.
- **Billing Admin**: Accesses invoices, payment methods, and tax documents without administrative access to workspace data.
- **Member**: Standard access to create, edit, and collaborate on workspace resources.
- **Viewer**: Read-only access; free on Growth and Enterprise plans.

## Changing a Member's Role

1. Navigate to **Settings > Members**.
2. Find the user and click their current role dropdown.
3. Select the new role. Changes take effect immediately on their next request.
""",
    ),
    ArticleSpec(
        slug="transferring-workspace-ownership",
        title="Transferring Workspace Ownership",
        category="accounts",
        updated_at="2026-10-20",
        body="""## When to Transfer Ownership

Transferring ownership is recommended when the current Workspace Owner leaves the organization or transitions to another team.

## How to Transfer Ownership

1. Sign in as the current **Workspace Owner**.
2. Go to **Settings > Members**.
3. Ensure the recipient is already an active **Admin** or **Member** in the workspace.
4. Click the three-dot menu next to their name and choose **Transfer Ownership**.
5. Confirm by entering your password or 2FA code.

## What If the Current Owner Has Left the Company?

If the sole Workspace Owner is unreachable and their corporate email is deactivated, an existing Admin can contact `support@acmesaas.example.com` with domain verification (DNS TXT record) to request an emergency ownership transfer.
""",
    ),
    ArticleSpec(
        slug="changing-your-account-email-address",
        title="Changing Your Account Email Address",
        category="accounts",
        updated_at="2026-11-04",
        body="""## Updating Your Email

1. Click your profile avatar in the bottom-left corner and select **Account Settings**.
2. Under **Email Address**, click **Change Email**.
3. Enter your new email address and confirm with your current password.
4. Click the verification link sent to your **new** email address to finalize the update.

## Restrictions

- You cannot change your email to an address that is already registered to another AcmeSaaS account.
- If your workspace enforces **Domain Capture** or **SAML SSO**, your email address is managed by your identity provider and cannot be edited manually in Account Settings.
""",
    ),
    ArticleSpec(
        slug="deleting-your-account-or-workspace",
        title="Deleting Your Personal Account or Workspace",
        category="accounts",
        updated_at="2026-11-21",
        body="""## Deleting a Personal Account

1. Go to **Account Settings > Danger Zone**.
2. Click **Delete My Account**.
3. If you are the sole Owner of any active paid workspaces, you must transfer ownership or cancel and delete those workspaces first.

## Deleting an Entire Workspace

Only a **Workspace Owner** can delete a workspace:

1. Navigate to **Settings > General > Danger Zone**.
2. Click **Delete Workspace** and type the workspace slug to confirm.

## Recovery Window

Workspace deletion is soft-deleted for **14 days**. During those 14 days, the Workspace Owner can contact support to restore the workspace. After 14 days, all databases, files, and audit logs are permanently purged and cannot be recovered.
""",
    ),
    # -------------------------------------------------------------------------
    # SECURITY (6 articles)
    # -------------------------------------------------------------------------
    ArticleSpec(
        slug="enabling-two-factor-authentication",
        title="Enabling Two-Factor Authentication (2FA)",
        category="security",
        updated_at="2026-11-16",
        body="""## Supported 2FA Methods

AcmeSaaS supports time-based one-time passwords (**TOTP** via authenticator apps like 1Password, Google Authenticator, or Authy) and **hardware security keys** (WebAuthn / FIDO2 such as YubiKey). SMS-based 2FA is not supported due to SIM-swapping risks.

## Setting Up TOTP 2FA

1. Open **Account Settings > Security > Two-Factor Authentication**.
2. Click **Enable 2FA** and scan the QR code with your authenticator app.
3. Enter the 6-digit code generated by the app to verify.
4. Download and store your **10 single-use recovery codes** in a secure password manager.

## Enforcing 2FA Across Your Workspace

Workspace Owners on Growth and Enterprise plans can require 2FA for all members under **Settings > Security > Authentication Policies**. Members without 2FA will be prompted to enroll on their next login.
""",
    ),
    ArticleSpec(
        slug="configuring-saml-single-sign-on",
        title="Configuring SAML 2.0 Single Sign-On (SSO)",
        category="security",
        updated_at="2026-11-14",
        body="""## Prerequisites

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
""",
    ),
    ArticleSpec(
        slug="api-keys-and-token-rotation",
        title="Managing API Keys and Token Rotation",
        category="security",
        updated_at="2026-11-11",
        body="""## Creating an API Key

1. Navigate to **Settings > Developer > API Keys**.
2. Click **Create API Key**, give it a descriptive name, and select the minimum required scopes (`read`, `write`, or `admin`).
3. Copy the key immediately—for security, AcmeSaaS displays the full secret only once.

## Best Practices for Key Security

- Never commit API keys to Git repositories or expose them in client-side browser code.
- Store keys in environment variables or a secrets manager (AWS Secrets Manager, HashiCorp Vault).
- Set an expiration date (30, 90, or 365 days) when generating production keys.

## Zero-Downtime Key Rotation

You can hold up to **5 active API keys** per workspace. To rotate a key without downtime, create a new key, update your application's environment configuration, verify traffic on the new key, and then revoke the old key.
""",
    ),
    ArticleSpec(
        slug="audit-logs-and-security-events",
        title="Audit Logs and Security Event Monitoring",
        category="security",
        updated_at="2026-11-06",
        body="""## What Audit Logs Capture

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
""",
    ),
    ArticleSpec(
        slug="data-encryption-and-compliance-soc2",
        title="Data Encryption, SOC 2, and GDPR Compliance",
        category="security",
        updated_at="2026-11-17",
        body="""## Encryption Standards

- **In Transit**: All traffic to AcmeSaaS is encrypted using **TLS 1.3** (with TLS 1.2 minimum fallback) and HSTS enabled.
- **At Rest**: Customer data, attachments, and database backups are encrypted using **AES-256** with managed key rotation.

## Compliance Certifications

AcmeSaaS maintains an annual **SOC 2 Type II** attestation and is **ISO 27001** certified. Enterprise customers can request our latest SOC 2 report and penetration test summary from **Settings > Security > Trust Center**.

## GDPR and Data Processing Addendums (DPA)

We support GDPR compliance, including EU data residency options (Frankfurt region) for Enterprise workspaces and a pre-signed **Data Processing Addendum (DPA)** available upon request or via the Trust Center.
""",
    ),
    ArticleSpec(
        slug="session-management-and-ip-allowlisting",
        title="Session Management and IP Allowlisting",
        category="security",
        updated_at="2026-10-28",
        body="""## Managing Active Sessions

Users can view all active browser and mobile sessions under **Account Settings > Security > Active Sessions**, including device type, approximate location, and last active timestamp. Click **Revoke Session** or **Sign Out All Devices** to invalidate refresh tokens immediately.

## Workspace Session Timeouts

Admins on Growth and Enterprise plans can set an idle session timeout between **1 hour** and **30 days** (default is 14 days).

## IP Allowlisting (Enterprise)

Enterprise workspaces can restrict dashboard and API access to specific corporate VPN or office CIDR ranges:

1. Go to **Settings > Security > Network Access**.
2. Add one or more IPv4 CIDR blocks (e.g., `203.0.113.0/24`).
3. Ensure your current IP is included before enabling enforcement so you do not lock yourself out.
""",
    ),
    # -------------------------------------------------------------------------
    # INTEGRATIONS (6 articles)
    # -------------------------------------------------------------------------
    ArticleSpec(
        slug="slack-integration-setup-and-notifications",
        title="Setting Up the Slack Integration",
        category="integrations",
        updated_at="2026-11-13",
        body="""## Overview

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
""",
    ),
    ArticleSpec(
        slug="webhooks-configuration-and-signatures",
        title="Configuring Webhooks and Verifying Signatures",
        category="integrations",
        updated_at="2026-11-20",
        body="""## Creating a Webhook Endpoint

1. Navigate to **Settings > Developer > Webhooks**.
2. Click **Add Endpoint** and enter your HTTPS URL (HTTP endpoints are rejected in production).
3. Select the events you want to subscribe to (e.g., `invoice.paid`, `member.added`, `ticket.created`).

## Verifying Webhook Signatures

Every webhook request includes an `X-Acme-Signature` header containing an **HMAC-SHA256** hex digest of the raw request body, signed with your endpoint's signing secret. Always verify this signature using a constant-time comparison before processing the payload.

## Retries and Delivery Logs

If your endpoint does not return a `2xx` status code within **10 seconds**, AcmeSaaS retries delivery with exponential backoff up to **8 times** over 24 hours. Failed deliveries can be inspected and manually replayed from the Webhook Logs tab.
""",
    ),
    ArticleSpec(
        slug="salesforce-crm-sync-guide",
        title="Salesforce CRM Integration and Field Mapping",
        category="integrations",
        updated_at="2026-11-09",
        body="""## Overview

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
""",
    ),
    ArticleSpec(
        slug="github-integration-for-issue-tracking",
        title="GitHub Integration for Issue Linking",
        category="integrations",
        updated_at="2026-10-29",
        body="""## Overview

Link customer conversations and bug reports in AcmeSaaS directly to GitHub Issues so engineering and support teams stay aligned without manual status checks.

## Installation

1. Go to **Settings > Integrations > GitHub** and click **Install GitHub App**.
2. Select your GitHub organization and grant access to either all repositories or specific repositories.

## Linking and Creating Issues

Inside any AcmeSaaS ticket, click **Link GitHub Issue** to attach an existing issue or create a new one. When the linked GitHub Issue is closed or merged, AcmeSaaS posts an internal note on the ticket automatically.

## Permissions Required

The GitHub App requests **Read & Write** access to Issues and **Read-only** access to Repository Metadata. It never requests access to your source code.
""",
    ),
    ArticleSpec(
        slug="zapier-and-make-automation-workflows",
        title="Automating Workflows with Zapier and Make",
        category="integrations",
        updated_at="2026-11-03",
        body="""## Overview

Use Zapier or Make (formerly Integromat) to connect AcmeSaaS with 5,000+ apps—such as Google Sheets, Notion, HubSpot, and Jira—without writing custom webhook code.

## Authenticating with Zapier

1. In Zapier, search for the **AcmeSaaS** app and select a trigger or action.
2. When prompted to connect an account, paste an AcmeSaaS **API Key** with `read` and `write` scopes.

## Popular Triggers and Actions

- **Triggers**: New Member Added, Invoice Paid, Subscription Canceled, New Support Ticket.
- **Actions**: Create User Invitation, Update Workspace Metadata, Add Internal Ticket Note.

## Rate Limits

Zapier and Make requests count toward your workspace's standard API rate limit. Polling triggers check for new items every 1 to 15 minutes depending on your Zapier plan; instant triggers use webhooks behind the scenes.
""",
    ),
    ArticleSpec(
        slug="google-workspace-and-scim-provisioning",
        title="SCIM User Provisioning with Okta and Entra ID",
        category="integrations",
        updated_at="2026-11-18",
        body="""## Overview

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
""",
    ),
]


def render_article(spec: ArticleSpec) -> str:
    """Format an article with YAML frontmatter and Markdown body."""
    url = f"{BASE_URL}/{spec.category}/{spec.slug}"
    frontmatter = (
        "---\n"
        f'title: "{spec.title}"\n'
        f'url: "{url}"\n'
        f'category: "{spec.category}"\n'
        f'updated_at: "{spec.updated_at}"\n'
        "---\n\n"
    )
    return f"{frontmatter}# {spec.title}\n\n{spec.body.strip()}\n"


def generate_articles(output_dir: Path, clean: bool = False) -> list[Path]:
    """Write all sample help-center articles to output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    if clean:
        for existing in output_dir.glob("*.md"):
            existing.unlink()

    written: list[Path] = []
    for index, spec in enumerate(ARTICLES, start=1):
        filename = f"{index:02d}_{spec.category}_{spec.slug}.md"
        path = output_dir / filename
        path.write_text(render_article(spec), encoding="utf-8")
        written.append(path)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 30 realistic help-center Markdown articles with YAML frontmatter."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/help_articles"),
        help="Directory to write generated Markdown articles (default: data/help_articles).",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Remove existing .md files in output-dir before generating.",
    )
    args = parser.parse_args()
    written = generate_articles(args.output_dir, clean=args.clean)
    print(f"Generated {len(written)} help-center articles in {args.output_dir}")


if __name__ == "__main__":
    main()
