import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Flask, jsonify
from google.api_core.exceptions import GoogleAPIError
from google.cloud import asset_v1
from googleapiclient.discovery import build

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("smart-parking")

TIMEZONE_ALIASES = {
    "eastern": "America/New_York",
    "central": "America/Chicago",
    "mountain": "America/Denver",
    "pacific": "America/Los_Angeles",
    "utc": "UTC",
}

SCHEDULE_RE = re.compile(r"^(\d{2})(\d{2})_(\d)-(\d)_([A-Za-z_\-/]+)$")


@dataclass
class Schedule:
    minute_of_day: int
    day_start: int
    day_end: int
    timezone: str


def _to_bool(value: str, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _parse_schedule(spec: str) -> Schedule | None:
    if not spec:
        return None

    match = SCHEDULE_RE.match(spec.strip())
    if not match:
        return None

    hh = int(match.group(1))
    mm = int(match.group(2))
    day_start = int(match.group(3))
    day_end = int(match.group(4))
    tz_alias = match.group(5).strip().lower()

    if hh > 23 or mm > 59:
        return None
    if day_start < 1 or day_end > 7 or day_start > day_end:
        return None

    timezone_name = TIMEZONE_ALIASES.get(tz_alias, tz_alias)
    try:
        ZoneInfo(timezone_name)
    except Exception:
        return None

    return Schedule(
        minute_of_day=(hh * 60) + mm,
        day_start=day_start,
        day_end=day_end,
        timezone=timezone_name,
    )


def _in_day_range(now_day: int, schedule: Schedule) -> bool:
    return schedule.day_start <= now_day <= schedule.day_end


def _is_running_window(now: datetime, stop_schedule: Schedule, start_schedule: Schedule | None) -> bool:
    now_minute = now.hour * 60 + now.minute
    now_day = now.isoweekday()

    if start_schedule is None:
        if not _in_day_range(now_day, stop_schedule):
            return True
        return now_minute < stop_schedule.minute_of_day

    if not _in_day_range(now_day, stop_schedule):
        return False

    start_minute = start_schedule.minute_of_day
    stop_minute = stop_schedule.minute_of_day

    if start_minute < stop_minute:
        return start_minute <= now_minute < stop_minute
    return now_minute >= start_minute or now_minute < stop_minute


def _parse_compute_instance_name(full_name: str):
    match = re.match(
        r"^//compute\.googleapis\.com/projects/([^/]+)/zones/([^/]+)/instances/([^/]+)$",
        full_name,
    )
    if not match:
        return None
    return match.group(1), match.group(2), match.group(3)


def _parse_node_pool_name(full_name: str):
    match = re.match(
        r"^//container\.googleapis\.com/projects/([^/]+)/locations/([^/]+)/clusters/([^/]+)/nodePools/([^/]+)$",
        full_name,
    )
    if not match:
        return None
    return match.group(1), match.group(2), match.group(3), match.group(4)


def _parse_sql_instance_name(full_name: str):
    match = re.match(
        r"^//sqladmin\.googleapis\.com/projects/([^/]+)/instances/([^/]+)$",
        full_name,
    )
    if not match:
        return None
    return match.group(1), match.group(2)


class SmartParking:
    def __init__(self):
        self.default_stoptime = os.getenv("DEFAULT_STOPTIME", "1730_1-5_eastern")
        self.folder_scopes = [x.strip() for x in os.getenv("FOLDER_SCOPES", "").split(",") if x.strip()]
        self.resource_types = [
            x.strip() for x in os.getenv("RESOURCE_TYPES", "compute.googleapis.com/Instance,container.googleapis.com/NodePool,sqladmin.googleapis.com/Instance").split(",") if x.strip()
        ]
        self.max_actions = int(os.getenv("MAX_ACTIONS_PER_RUN", "200"))
        self.dry_run = _to_bool(os.getenv("DRY_RUN", "true"), default=True)

        self.asset_client = asset_v1.AssetServiceClient()
        self.compute = build("compute", "v1", cache_discovery=False)
        self.container = build("container", "v1", cache_discovery=False)
        self.sqladmin = build("sqladmin", "v1beta4", cache_discovery=False)

        self.cluster_autopilot_cache = {}

    def run(self):
        if not self.folder_scopes:
            raise ValueError("FOLDER_SCOPES must include at least one folder scope")

        actions = []
        errors = []

        for folder_scope in self.folder_scopes:
            resources = self._list_resources(folder_scope)
            for resource in resources:
                try:
                    action = self._evaluate_resource(resource)
                    if action is not None:
                        actions.append(action)
                except Exception as exc:
                    errors.append(f"{resource.name}: {exc}")

        if len(actions) > self.max_actions:
            actions = actions[: self.max_actions]
            logger.warning("Action list exceeded MAX_ACTIONS_PER_RUN and was truncated")

        executed = []
        for action in actions:
            if self.dry_run:
                logger.info("Dry-run action: %s", action)
                executed.append({"action": action, "status": "dry-run"})
                continue

            try:
                self._execute(action)
                executed.append({"action": action, "status": "executed"})
            except Exception as exc:
                executed.append({"action": action, "status": "failed", "error": str(exc)})

        return {
            "dry_run": self.dry_run,
            "discovered_actions": len(actions),
            "executed_actions": executed,
            "errors": errors,
        }

    def _list_resources(self, scope: str):
        request = asset_v1.SearchAllResourcesRequest(
            scope=scope,
            asset_types=self.resource_types,
            read_mask="name,assetType,labels",
        )

        resources = []
        pager = self.asset_client.search_all_resources(request=request)
        for resource in pager:
            resources.append(resource)
        return resources

    def _evaluate_resource(self, resource):
        labels = dict(resource.labels) if resource.labels is not None else {}

        stoptime_spec = labels.get("stoptime", self.default_stoptime)
        stop_schedule = _parse_schedule(stoptime_spec)
        if stop_schedule is None:
            stop_schedule = _parse_schedule(self.default_stoptime)
            if stop_schedule is None:
                raise ValueError("DEFAULT_STOPTIME is invalid")

        start_schedule = _parse_schedule(labels.get("starttime", ""))

        now = datetime.now(ZoneInfo(stop_schedule.timezone))
        should_run = _is_running_window(now, stop_schedule, start_schedule)

        if resource.asset_type == "compute.googleapis.com/Instance":
            return self._compute_action(resource.name, should_run)

        if resource.asset_type == "container.googleapis.com/NodePool":
            return self._nodepool_action(resource.name, should_run)

        if resource.asset_type == "sqladmin.googleapis.com/Instance":
            return self._cloudsql_action(resource.name, should_run)

        return None

    def _compute_action(self, resource_name: str, should_run: bool):
        parsed = _parse_compute_instance_name(resource_name)
        if parsed is None:
            return None

        project, zone, instance = parsed

        details = (
            self.compute.instances()
            .get(project=project, zone=zone, instance=instance)
            .execute()
        )

        if details.get("managedBy"):
            return None

        status = details.get("status")
        if should_run and status == "TERMINATED":
            return {"type": "compute_start", "project": project, "zone": zone, "instance": instance}
        if not should_run and status == "RUNNING":
            return {"type": "compute_stop", "project": project, "zone": zone, "instance": instance}

        return None

    def _nodepool_action(self, resource_name: str, should_run: bool):
        parsed = _parse_node_pool_name(resource_name)
        if parsed is None:
            return None

        project, location, cluster, nodepool = parsed

        cluster_key = f"{project}/{location}/{cluster}"
        autopilot = self.cluster_autopilot_cache.get(cluster_key)
        if autopilot is None:
            cluster_payload = (
                self.container.projects()
                .locations()
                .clusters()
                .get(name=f"projects/{project}/locations/{location}/clusters/{cluster}")
                .execute()
            )
            autopilot = bool(cluster_payload.get("autopilot", {}).get("enabled", False))
            self.cluster_autopilot_cache[cluster_key] = autopilot

        if autopilot:
            return None

        nodepool_name = f"projects/{project}/locations/{location}/clusters/{cluster}/nodePools/{nodepool}"
        payload = self.container.projects().locations().clusters().nodePools().get(name=nodepool_name).execute()

        autoscaling = payload.get("autoscaling", {})
        current_count = payload.get("initialNodeCount", 0)

        if should_run and current_count == 0:
            target = autoscaling.get("minNodeCount", 1) or 1
            return {
                "type": "nodepool_set_size",
                "name": nodepool_name,
                "node_count": target,
            }

        if not should_run and current_count > 0:
            return {
                "type": "nodepool_set_size",
                "name": nodepool_name,
                "node_count": 0,
            }

        return None

    def _cloudsql_action(self, resource_name: str, should_run: bool):
        parsed = _parse_sql_instance_name(resource_name)
        if parsed is None:
            return None

        project, instance = parsed
        payload = self.sqladmin.instances().get(project=project, instance=instance).execute()

        settings = payload.get("settings", {})
        current_policy = settings.get("activationPolicy", "ALWAYS")
        target_policy = "ALWAYS" if should_run else "NEVER"

        if current_policy == target_policy:
            return None

        return {
            "type": "cloudsql_activation_policy",
            "project": project,
            "instance": instance,
            "policy": target_policy,
        }

    def _execute(self, action: dict):
        action_type = action["type"]

        if action_type == "compute_start":
            (
                self.compute.instances()
                .start(
                    project=action["project"],
                    zone=action["zone"],
                    instance=action["instance"],
                )
                .execute()
            )
            return

        if action_type == "compute_stop":
            (
                self.compute.instances()
                .stop(
                    project=action["project"],
                    zone=action["zone"],
                    instance=action["instance"],
                )
                .execute()
            )
            return

        if action_type == "nodepool_set_size":
            body = {"nodeCount": action["node_count"]}
            (
                self.container.projects()
                .locations()
                .clusters()
                .nodePools()
                .setSize(name=action["name"], body=body)
                .execute()
            )
            return

        if action_type == "cloudsql_activation_policy":
            body = {
                "settings": {
                    "activationPolicy": action["policy"],
                }
            }
            (
                self.sqladmin.instances()
                .patch(
                    project=action["project"],
                    instance=action["instance"],
                    body=body,
                )
                .execute()
            )
            return

        raise ValueError(f"Unsupported action type: {action_type}")


@app.get("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@app.post("/run")
def run_handler():
    try:
        runner = SmartParking()
        result = runner.run()
        return jsonify(result), 200
    except (ValueError, GoogleAPIError) as exc:
        logger.exception("Smart Parking failed")
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.exception("Smart Parking failed")
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
