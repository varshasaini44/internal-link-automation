# Internal Link Automation Pipeline

End-to-end SEO internal linking system that crawls websites, generates semantic embeddings, scores contextual anchor placements with Gemini, routes approved links to content teams via Google Sheets and Slack, and verifies live HTML implementation.

**Live Demo (Read-Only):** [Internal Link Approval Dashboard](https://app-link-automation-5jrranfcerqgq8djocxgdu.streamlit.app/)

## Architecture

```text
Sitemap Crawl (run.py)
  -> Supabase (pages table)
  -> Vector Embeddings (engine/embeddings.py)
  -> Candidate Matching & Gemini Scoring (engine/pipeline.py)
  -> Streamlit Dashboard (app/dashboard.py)
       ├── Tab 1: Approval Queue (Read-Only Demo / Admin Unlock)
       │     -> Auto Handoff: Google Sheets + Slack Webhooks (workflow/handoff.py)
       └── Tab 2: Orphan Pages & Link Equity Analytics (workflow/analytics.py)
  -> Live HTML Verification (workflow/verification.py)
  -> Weekly & On-Demand Cloud Runs (.github/workflows/auto_pipeline.yml)