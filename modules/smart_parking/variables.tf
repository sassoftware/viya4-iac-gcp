variable "project_id" {
  description = "Project where Smart Parking control plane resources are deployed"
  type        = string
}

variable "region" {
  description = "Region for Cloud Run and Cloud Scheduler"
  type        = string
}

variable "service_name" {
  description = "Cloud Run service name"
  type        = string
  default     = "smart-parking"
}

variable "scheduler_job_name" {
  description = "Cloud Scheduler job name"
  type        = string
  default     = "smart-parking-every-20-min"
}

variable "scheduler_cron" {
  description = "Cron schedule used by Cloud Scheduler"
  type        = string
  default     = "*/20 * * * *"
}

variable "scheduler_timezone" {
  description = "Time zone for Cloud Scheduler execution"
  type        = string
  default     = "Etc/UTC"
}

variable "container_image" {
  description = "Container image for Smart Parking service"
  type        = string
}

variable "service_account_name" {
  description = "Service account ID for Smart Parking runtime"
  type        = string
  default     = "smart-parking-sa"
}

variable "scheduler_service_account_name" {
  description = "Service account ID used by Cloud Scheduler to invoke Cloud Run"
  type        = string
  default     = "smart-parking-scheduler-sa"
}

variable "folder_ids" {
  description = "List of folder IDs or full folder scopes (for example 123456789012 or folders/123456789012)"
  type        = list(string)
}

variable "default_stoptime" {
  description = "Default stoptime label value applied when stoptime is missing or invalid"
  type        = string
  default     = "1730_1-5_eastern"
}

variable "dry_run" {
  description = "When true, Smart Parking logs actions but does not change resource states"
  type        = bool
  default     = true
}

variable "max_actions_per_run" {
  description = "Safety guardrail to cap number of resource actions in one run"
  type        = number
  default     = 200
}

variable "resource_types" {
  description = "Asset types evaluated by Smart Parking"
  type        = list(string)
  default = [
    "compute.googleapis.com/Instance",
    "container.googleapis.com/NodePool",
    "sqladmin.googleapis.com/Instance",
  ]
}

variable "additional_env" {
  description = "Additional environment variables for the Smart Parking service"
  type        = map(string)
  default     = {}
}

variable "runtime_roles" {
  description = "Project IAM roles granted to the Smart Parking runtime service account"
  type        = list(string)
  default = [
    "roles/cloudasset.viewer",
    "roles/compute.instanceAdmin.v1",
    "roles/container.admin",
    "roles/cloudsql.admin",
    "roles/logging.logWriter",
  ]
}

variable "tags" {
  description = "Labels to apply on created control plane resources where supported"
  type        = map(any)
  default     = {}
}
