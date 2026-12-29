---
title: "GitHub Integration for Issue Linking"
url: "https://help.acmesaas.example.com/articles/integrations/github-integration-for-issue-tracking"
category: "integrations"
updated_at: "2026-10-29"
---

# GitHub Integration for Issue Linking

## Overview

Link customer conversations and bug reports in AcmeSaaS directly to GitHub Issues so engineering and support teams stay aligned without manual status checks.

## Installation

1. Go to **Settings > Integrations > GitHub** and click **Install GitHub App**.
2. Select your GitHub organization and grant access to either all repositories or specific repositories.

## Linking and Creating Issues

Inside any AcmeSaaS ticket, click **Link GitHub Issue** to attach an existing issue or create a new one. When the linked GitHub Issue is closed or merged, AcmeSaaS posts an internal note on the ticket automatically.

## Permissions Required

The GitHub App requests **Read & Write** access to Issues and **Read-only** access to Repository Metadata. It never requests access to your source code.
