# Smart Parking service

This directory contains a reference implementation for the Smart Parking Cloud Run service.

## Behavior

- Runs every 20 minutes via Cloud Scheduler
- Scopes resource discovery to configured folders only
- Supports labels:
  - stoptime (required for explicit control)
  - starttime (optional)
- Applies default stoptime when missing or invalid
- Supports Compute Engine VM, GKE node pool, and Cloud SQL controls
- Skips MIG-managed Compute Engine VMs
- Skips GKE Autopilot clusters

## Label format

HHMM_DayRange_Timezone

Examples:

- 1730_1-5_eastern
- 0800_1-5_eastern

## Container build example

gcloud builds submit --tag us-central1-docker.pkg.dev/PROJECT/REPO/smart-parking:latest

## Runtime environment variables

- FOLDER_SCOPES: comma-separated folder scopes such as folders/123456789012,folders/234567890123
- RESOURCE_TYPES: comma-separated Cloud Asset types
- DEFAULT_STOPTIME: default label value when stoptime is missing or invalid
- DRY_RUN: true or false
- MAX_ACTIONS_PER_RUN: safety action cap

## Notes

- Keep DRY_RUN=true during onboarding.
- Validate schedules and logs before enabling active mode.
- Cloud SQL behavior can depend on engine and edition capabilities.
