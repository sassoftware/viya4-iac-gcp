output "service_url" {
  description = "Smart Parking Cloud Run URL"
  value       = google_cloud_run_v2_service.smart_parking.uri
}

output "runtime_service_account" {
  description = "Runtime service account email"
  value       = google_service_account.runtime.email
}

output "scheduler_job_name" {
  description = "Cloud Scheduler job name"
  value       = google_cloud_scheduler_job.smart_parking.name
}
