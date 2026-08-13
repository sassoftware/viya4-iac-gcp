locals {
  normalized_folder_scopes = [
    for folder in var.folder_ids : startswith(folder, "folders/") ? folder : "folders/${folder}"
  ]

  env = merge(
    {
      FOLDER_SCOPES        = join(",", local.normalized_folder_scopes)
      RESOURCE_TYPES       = join(",", var.resource_types)
      DEFAULT_STOPTIME     = var.default_stoptime
      DRY_RUN              = tostring(var.dry_run)
      MAX_ACTIONS_PER_RUN  = tostring(var.max_actions_per_run)
      SCHEDULER_INTERVAL_M = "20"
    },
    var.additional_env,
  )
}

resource "google_service_account" "runtime" {
  account_id   = var.service_account_name
  display_name = "Smart Parking runtime"
}

resource "google_service_account" "scheduler" {
  account_id   = var.scheduler_service_account_name
  display_name = "Smart Parking scheduler invoker"
}

resource "google_project_iam_member" "runtime_roles" {
  for_each = toset(var.runtime_roles)

  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.runtime.email}"
}

resource "google_cloud_run_v2_service" "smart_parking" {
  name     = var.service_name
  location = var.region

  template {
    service_account = google_service_account.runtime.email

    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }

    containers {
      image = var.container_image

      dynamic "env" {
        for_each = local.env
        content {
          name  = env.key
          value = env.value
        }
      }
    }
  }

  labels = {
    for key, value in var.tags : key => tostring(value)
  }
}

resource "google_cloud_run_v2_service_iam_member" "scheduler_invoker" {
  location = google_cloud_run_v2_service.smart_parking.location
  name     = google_cloud_run_v2_service.smart_parking.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.scheduler.email}"
}

resource "google_cloud_scheduler_job" "smart_parking" {
  name      = var.scheduler_job_name
  project   = var.project_id
  region    = var.region
  schedule  = var.scheduler_cron
  time_zone = var.scheduler_timezone

  http_target {
    http_method = "POST"
    uri         = "${google_cloud_run_v2_service.smart_parking.uri}/run"

    oidc_token {
      service_account_email = google_service_account.scheduler.email
      audience              = google_cloud_run_v2_service.smart_parking.uri
    }
  }

  retry_config {
    retry_count = 1
  }
}
