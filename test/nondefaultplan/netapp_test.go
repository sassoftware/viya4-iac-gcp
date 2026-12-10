// Copyright © 2025, SAS Institute Inc., Cary, NC, USA. All Rights Reserved.
// SPDX-License-Identifier: Apache-2.0

package nondefaultplan

import (
	"test/helpers"
	"testing"

	"github.com/stretchr/testify/assert"
)

// Test the default variables when using the sample-input-defaults.tfvars file
// with storage_type set to "ha". This should engage the Azure NetApp Files module,
// with the default values as tested herein.
func TestPlanNetApp(t *testing.T) {
	t.Parallel()

	variables := helpers.GetDefaultPlanVars(t)
	variables["prefix"] = "net-app"
	variables["storage_type"] = "ha"
	variables["storage_type_backend"] = "netapp"
	variables["default_nodepool_locations"] = "us-east1-b,us-east1-c"
	variables["nodepools_locations"] = "us-east1-b,us-east1-c"
	variables["regional"] = true
	variables["netapp_protocols"] = []string{"NFSV4"}

	tests := map[string]helpers.TestCase{
		"poolExists": {
			Expected:          `nil`,
			ResourceMapName:   "module.google_netapp[0].google_netapp_storage_pool.netapp-tf-pool",
			AttributeJsonPath: "{$}",
			AssertFunction:    assert.NotEqual,
		},
		"poolServiceLevel": {
			Expected:          `STANDARD`,
			ResourceMapName:   "module.google_netapp[0].google_netapp_storage_pool.netapp-tf-pool",
			AttributeJsonPath: "{$.service_level}",
		},
		"poolTypeNotSetForNonFlex": {
			// A null/absent attribute on an existing resource resolves to "" (not the "nil"
			// sentinel, which is only returned when the resource map itself isn't found).
			Expected:          ``,
			ResourceMapName:   "module.google_netapp[0].google_netapp_storage_pool.netapp-tf-pool",
			AttributeJsonPath: "{$.type}",
		},
		"capactityGib": {
			Expected:          `2048`,
			ResourceMapName:   "module.google_netapp[0].google_netapp_storage_pool.netapp-tf-pool",
			AttributeJsonPath: "{$.capacity_gib}",
		},
		"volumeExists": {
			Expected:          `nil`,
			ResourceMapName:   "module.google_netapp[0].google_netapp_volume.netapp-nfs-volume",
			AttributeJsonPath: "{$}",
			AssertFunction:    assert.NotEqual,
		},
		// STANDARD/PREMIUM/EXTREME service levels require hyphens in volume_id and reject
		"volumeName": {
			Expected:          `net-app-netapp-volume`,
			ResourceMapName:   "module.google_netapp[0].google_netapp_volume.netapp-nfs-volume",
			AttributeJsonPath: "{$.name}",
		},
		"volumeProtocols": {
			Expected:          `["NFSV4"]`,
			ResourceMapName:   "module.google_netapp[0].google_netapp_volume.netapp-nfs-volume",
			AttributeJsonPath: "{$.protocols}",
			AssertFunction:    assert.Contains,
		},
		"shareName": {
			Expected:          `net-app-export`,
			ResourceMapName:   "module.google_netapp[0].google_netapp_volume.netapp-nfs-volume",
			AttributeJsonPath: "{$.share_name}",
		},
		"communityNetappPrivateIpAllocEnabled": {
			Expected:          `nil`,
			ResourceMapName:   "module.google_netapp[0].google_compute_global_address.private_ip_alloc[0]",
			AttributeJsonPath: "{$}",
			AssertFunction:    assert.NotEqual,
		},
		"communityNetappRouteUpdatesEnabled": {
			Expected:          `nil`,
			ResourceMapName:   "module.google_netapp[0].google_compute_network_peering_routes_config.route_updates[0]",
			AttributeJsonPath: "{$}",
			AssertFunction:    assert.NotEqual,
		},
		"communityNetappServiceNetworkingConnectionEnabled": {
			Expected:          `nil`,
			ResourceMapName:   "module.google_netapp[0].google_service_networking_connection.default[0]",
			AttributeJsonPath: "{$}",
			AssertFunction:    assert.NotEqual,
		},
	}

	plan := helpers.GetPlan(t, variables)
	helpers.RunTests(t, tests, plan)
}

// Test that a FLEX service level storage pool is provisioned as Flex Unified
// (type=UNIFIED), since Google no longer allows creating new Flex File pools.
func TestPlanNetAppFlex(t *testing.T) {
	t.Parallel()

	variables := helpers.GetDefaultPlanVars(t)
	variables["prefix"] = "net-app-flex"
	variables["storage_type"] = "ha"
	variables["storage_type_backend"] = "netapp"
	variables["netapp_service_level"] = "FLEX"
	variables["default_nodepool_locations"] = "us-east1-b,us-east1-c"
	variables["nodepools_locations"] = "us-east1-b,us-east1-c"
	variables["regional"] = true
	variables["netapp_protocols"] = []string{"NFSV4"}

	tests := map[string]helpers.TestCase{
		"poolServiceLevel": {
			Expected:          `FLEX`,
			ResourceMapName:   "module.google_netapp[0].google_netapp_storage_pool.netapp-tf-pool",
			AttributeJsonPath: "{$.service_level}",
		},
		"poolType": {
			Expected:          `UNIFIED`,
			ResourceMapName:   "module.google_netapp[0].google_netapp_storage_pool.netapp-tf-pool",
			AttributeJsonPath: "{$.type}",
		},
		// FLEX (Flex Unified) service level requires underscores in volume_id and rejects
		"volumeName": {
			Expected:          `net_app_flex_netapp_volume`,
			ResourceMapName:   "module.google_netapp[0].google_netapp_volume.netapp-nfs-volume",
			AttributeJsonPath: "{$.name}",
		},
	}

	plan := helpers.GetPlan(t, variables)
	helpers.RunTests(t, tests, plan)
}
