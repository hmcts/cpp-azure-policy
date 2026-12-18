#!/usr/bin/env python3
"""Generates policy.json for the CPP resource naming convention policy.

The policy rule is built from long, repeated Azure Policy template expressions,
so edit this script and re-run it rather than editing policy.json by hand:

    python3 policies/naming_convention/generate_policy.py
"""
import json
import os

MANAGEMENT_GROUP = "e2995d11-9947-4e78-9de6-d44e0603518e"
NAME = "CppResourceNamingConventionPolicy"
RG_TYPE = "Microsoft.Resources/subscriptions/resourceGroups"
AGENT_POOL_TYPE = "Microsoft.ContainerService/managedClusters/agentPools"

# Standard format: <abbreviation>-<layer[stack]>-<role>-<instance>[-<suffix>]
# (type, abbreviations, uniqueSuffix allowed because the name is globally unique)
STANDARD_RULES = [
    (RG_TYPE, ["rg"], False),
    ("Microsoft.Network/virtualNetworks", ["vnet"], False),
    ("Microsoft.Network/virtualNetworks/subnets", ["snet"], False),
    ("Microsoft.Network/networkSecurityGroups", ["nsg"], False),
    ("Microsoft.Network/routeTables", ["rt"], False),
    ("Microsoft.Network/publicIPAddresses", ["pip"], False),
    ("Microsoft.Network/networkInterfaces", ["nic"], False),
    ("Microsoft.Network/loadBalancers", ["lbi", "lbe"], False),
    ("Microsoft.Network/applicationGateways", ["agw"], False),
    ("Microsoft.Network/privateEndpoints", ["pep"], False),
    ("Microsoft.Network/azureFirewalls", ["afw"], False),
    ("Microsoft.Network/bastionHosts", ["bas"], False),
    ("Microsoft.Network/natGateways", ["ng"], False),
    ("Microsoft.Network/virtualNetworkGateways", ["vgw"], False),
    ("Microsoft.Network/localNetworkGateways", ["lgw"], False),
    ("Microsoft.Network/connections", ["con"], False),
    ("Microsoft.Network/dnsResolvers", ["dnspr"], False),
    ("Microsoft.Compute/virtualMachines", ["vm"], False),
    ("Microsoft.Compute/virtualMachineScaleSets", ["vmss"], False),
    ("Microsoft.Compute/disks", ["disk", "osdisk"], False),
    ("Microsoft.Compute/availabilitySets", ["avail"], False),
    ("Microsoft.ContainerService/managedClusters", ["aks"], False),
    ("Microsoft.App/containerApps", ["ca"], False),
    ("Microsoft.KeyVault/vaults", ["kv"], True),
    ("Microsoft.KeyVault/managedHSMs", ["kvmhsm"], True),
    ("Microsoft.DBforPostgreSQL/flexibleServers", ["pgsql"], True),
    ("Microsoft.Sql/servers", ["sql"], True),
    ("Microsoft.Sql/servers/databases", ["sqldb"], False),
    ("Microsoft.DocumentDB/databaseAccounts", ["cosmos"], True),
    ("Microsoft.Cache/Redis", ["redis"], True),
    ("Microsoft.ServiceBus/namespaces", ["sbns"], True),
    ("Microsoft.EventHub/namespaces", ["evhns"], True),
    ("Microsoft.Storage/storageAccounts/fileServices/shares", ["share"], False),
    ("Microsoft.Web/serverFarms", ["asp"], False),
    ("Microsoft.Web/sites", ["app", "func"], True),
    ("Microsoft.AppConfiguration/configurationStores", ["appcs"], True),
    ("Microsoft.ApiManagement/service", ["apim"], True),
    ("Microsoft.Insights/components", ["appi"], False),
    ("Microsoft.Insights/dataCollectionRules", ["dcr"], False),
    ("Microsoft.Insights/actionGroups", ["ag"], False),
    ("Microsoft.OperationalInsights/workspaces", ["log"], False),
    ("Microsoft.Dashboard/grafana", ["amg"], False),
    ("Microsoft.ManagedIdentity/userAssignedIdentities", ["id"], False),
    ("Microsoft.Automation/automationAccounts", ["aa"], False),
    ("Microsoft.RecoveryServices/vaults", ["rsv"], False),
    ("Microsoft.DataProtection/backupVaults", ["bvault"], False),
    ("Microsoft.CognitiveServices/accounts", ["oai", "ais"], True),
    ("Microsoft.Search/searchServices", ["srch"], True),
]

# Compact format (section 5.1): all elements, no separators, optional 3-char suffix.
COMPACT_RULES = {
    "Microsoft.Storage/storageAccounts": "st",
    "Microsoft.ContainerRegistry/registries": "cr",
    "Microsoft.Batch/batchAccounts": "ba",
    "Microsoft.Kusto/clusters": "dec",
    "Microsoft.AnalysisServices/servers": "as",
    "Microsoft.Compute/galleries": "gal",
}

# Section 3. Unnumbered codes are layer-level, hub or tenant-wide scopes.
ALL_SCOPES = ["ste", "dev", "sit", "sit01", "nft", "nft01", "mdv", "nl",
              "prp", "prp01", "prd", "prd01", "prx", "prx01", "mpd", "lv"]
MULTI_STACK_LAYERS = ["ste", "dev"]

RESERVED_SUBNETS = ["AzureBastionSubnet", "AzureFirewallSubnet", "AzureFirewallManagementSubnet",
                    "GatewaySubnet", "RouteServerSubnet"]

ALNUM = "'abcdefghijklmnopqrstuvwxyz0123456789'"

# ---- Expression helpers -----------------------------------------------------
N = "field('name')"
PARTS = f"split({N}, '-')"
COUNT = f"length({PARTS})"
FOUR_OR_FIVE = f"or(equals({COUNT}, 4), equals({COUNT}, 5))"


def seg(i):
    return f"if({FOUR_OR_FIVE}, {PARTS}[{i}], '')"


LAYER, ROLE, INSTANCE = seg(1), seg(2), seg(3)
SUFFIX = f"if(equals({COUNT}, 5), {PARTS}[4], '')"
IS_RG = f"equals(field('type'), '{RG_TYPE}')"


def compact_abbr():
    expr = "''"
    for t, a in reversed(list(COMPACT_RULES.items())):
        expr = f"if(equals(toLower(field('type')), '{t.lower()}'), '{a}', {expr})"
    return expr


ABBR = compact_abbr()
REST = f"skip({N}, length({ABBR}))"  # compact name after the abbreviation

LOWERCASE = {"value": f"[equals({N}, toLower({N}))]", "equals": True}


def rules_count(where, op):
    return {"count": {"value": "[parameters('namingRules')]", "name": "rule", "where": where}, **op}


TYPE_MATCHES_RULE = {"field": "type", "equals": "[current('rule').type]"}


def stack_suffix_ok(layer_expr):
    """layer_expr is <layer><2 digits> with layer in multiStackLayers and stack != 00."""
    head = f"if(greater(length({layer_expr}), 2), take({layer_expr}, sub(length({layer_expr}), 2)), '')"
    tail = f"if(greater(length({layer_expr}), 2), skip({layer_expr}, sub(length({layer_expr}), 2)), '')"
    return {"allOf": [
        {"value": f"[{head}]", "in": "[parameters('multiStackLayers')]"},
        {"value": f"[{tail}]", "match": "##"},
        {"value": f"[{tail}]", "notEquals": "00"},
    ]}


standard_valid = {"allOf": [
    LOWERCASE,
    # resource type abbreviation for the exact type
    rules_count({"allOf": [TYPE_MATCHES_RULE,
                           {"value": f"[first({PARTS})]", "in": "[current('rule').abbreviations]"}]},
                {"greater": 0}),
    # four elements, or five with an approved uniqueness suffix (section 6.2)
    {"anyOf": [
        {"value": f"[{COUNT}]", "equals": 4},
        {"allOf": [
            {"value": f"[{COUNT}]", "equals": 5},
            rules_count({"allOf": [TYPE_MATCHES_RULE, {"value": "[current('rule').uniqueSuffix]", "equals": True}]},
                        {"greater": 0}),
            {"value": f"[if(equals(length({SUFFIX}), 3), and(contains({ALNUM}, substring({SUFFIX}, 0, 1)), "
                      f"contains({ALNUM}, substring({SUFFIX}, 1, 1)), contains({ALNUM}, substring({SUFFIX}, 2, 1))), false())]",
             "equals": True},
        ]},
    ]},
    # layer, or layer + allocated stack
    {"anyOf": [{"value": f"[{LAYER}]", "in": "[parameters('allowedScopes')]"}, stack_suffix_ok(LAYER)]},
    # role: 1-8 chars, starts with a letter, lowercase letters and digits only, optionally from a register
    {"value": f"[length({ROLE})]", "greaterOrEquals": 1},
    {"value": f"[length({ROLE})]", "lessOrEquals": 8},
    {"value": f"[take({ROLE}, 1)]", "match": "?"},
    {"count": {"value": f"[range(0, min(length({ROLE}), 8))]", "name": "i", "where": {
        "value": f"[substring({ROLE}, current('i'), 1)]",
        "notIn": list("abcdefghijklmnopqrstuvwxyz0123456789")}}, "equals": 0},
    {"anyOf": [{"value": "[length(parameters('allowedRoles'))]", "equals": 0},
               {"value": f"[{ROLE}]", "in": "[parameters('allowedRoles')]"}]},
    # instance 01-99
    {"value": f"[{INSTANCE}]", "match": "##"},
    {"value": f"[{INSTANCE}]", "notEquals": "00"},
]}

compact_valid = {"allOf": [
    {"field": "type", "in": list(COMPACT_RULES)},
    LOWERCASE,
    {"field": "name", "notContains": "-"},
    {"field": "name", "notContains": "."},
    {"field": "name", "notContains": "_"},
    {"value": f"[take({N}, length({ABBR}))]", "equals": f"[{ABBR}]"},
    # <scope><role><instance>[<suffix>] after the abbreviation; role starts with a letter
    {"anyOf": [
        {"count": {"value": "[parameters('allowedScopes')]", "name": "scope", "where": {"allOf": [
            {"value": f"[take({REST}, length(current('scope')))]", "equals": "[current('scope')]"},
            {"value": f"[take(skip({REST}, length(current('scope'))), 1)]", "match": "?"},
            {"value": f"[sub(length({REST}), length(current('scope')))]", "greaterOrEquals": 3},
            {"value": f"[sub(length({REST}), length(current('scope')))]", "lessOrEquals": 13},
        ]}}, "greater": 0},
        {"count": {"value": "[parameters('multiStackLayers')]", "name": "layer", "where": {"allOf": [
            {"value": f"[take({REST}, add(length(current('layer')), 2))]", "match": "[concat(current('layer'), '##')]"},
            {"value": f"[take({REST}, add(length(current('layer')), 2))]", "notEquals": "[concat(current('layer'), '00')]"},
            {"value": f"[take(skip({REST}, add(length(current('layer')), 2)), 1)]", "match": "?"},
            {"value": f"[sub(length({REST}), add(length(current('layer')), 2))]", "greaterOrEquals": 3},
            {"value": f"[sub(length({REST}), add(length(current('layer')), 2))]", "lessOrEquals": 13},
        ]}}, "greater": 0},
    ]},
    # ends with the two-digit instance, optionally followed by a 3-char suffix
    {"anyOf": [
        {"value": f"[skip({N}, sub(length({N}), 2))]", "match": "##"},
        {"value": f"[take(skip({N}, sub(length({N}), 5)), 2)]", "match": "##"},
    ]},
]}

# Parent-relative AKS node pool names (section 5.2): <role alias><instance>, e.g. sys01
agent_pool_valid = {"allOf": [
    {"field": "type", "equals": AGENT_POOL_TYPE},
    LOWERCASE,
    {"value": f"[take({N}, 1)]", "match": "?"},
    {"value": f"[skip({N}, sub(length({N}), 2))]", "match": "##"},
    {"value": f"[skip({N}, sub(length({N}), 2))]", "notEquals": "00"},
    {"value": f"[length({N})]", "lessOrEquals": 12},
]}

policy_rule = {
    "if": {"allOf": [
        # resource type is in scope
        {"anyOf": [
            rules_count(TYPE_MATCHES_RULE, {"greater": 0}),
            {"field": "type", "in": list(COMPACT_RULES)},
            {"field": "type", "equals": AGENT_POOL_TYPE},
        ]},
        # Azure-generated resource groups (and their contents) are approved exceptions
        {"count": {"value": "[parameters('excludedResourceGroupPatterns')]", "name": "rgPattern", "where": {
            "value": f"[if({IS_RG}, field('name'), resourceGroup().name)]", "like": "[current('rgPattern')]"}},
         "equals": 0},
        # contents of service-managed resource groups are named by the service
        {"count": {"value": "[parameters('managedResourceGroupPatterns')]", "name": "managedRgPattern", "where": {
            "value": f"[if({IS_RG}, '', resourceGroup().name)]", "like": "[current('managedRgPattern')]"}},
         "equals": 0},
        # Azure-mandated subnet names (section 5.3)
        {"anyOf": [
            {"field": "type", "notEquals": "Microsoft.Network/virtualNetworks/subnets"},
            {"field": "name", "notIn": "[parameters('reservedSubnetNames')]"},
        ]},
        {"not": {"anyOf": [standard_valid, compact_valid, agent_pool_valid]}},
    ]},
    "then": {"effect": "[parameters('effect')]"},
}

parameters = {
    "effect": {
        "type": "String",
        "allowedValues": ["Audit", "Deny", "Disabled"],
        "defaultValue": "Audit",
        "metadata": {"displayName": "Effect",
                     "description": "Audit reports non-compliant names; Deny blocks create and update requests with non-compliant names."},
    },
    "namingRules": {
        "type": "Array",
        "defaultValue": [{"type": t, "abbreviations": a, "uniqueSuffix": s} for t, a, s in STANDARD_RULES],
        "metadata": {"displayName": "Standard format resource types",
                     "description": "Resource types using <abbreviation>-<layer[stack]>-<role>-<instance>, their approved abbreviation(s), and whether the globally-unique suffix (-xxx) is allowed."},
    },
    "allowedScopes": {
        "type": "Array",
        "defaultValue": ALL_SCOPES,
        "metadata": {"displayName": "Approved layer/stack codes",
                     "description": "Approved layer codes and allocated stack IDs from the central register (e.g. dev, sit01, mdv, nl)."},
    },
    "multiStackLayers": {
        "type": "Array",
        "defaultValue": MULTI_STACK_LAYERS,
        "metadata": {"displayName": "Layers with numbered stacks",
                     "description": "Layers whose stacks are allocated as <layer>01-<layer>99 (e.g. ste, dev)."},
    },
    "allowedRoles": {
        "type": "Array",
        "defaultValue": [],
        "metadata": {"displayName": "Approved roles",
                     "description": "Approved role codes from the role register. Leave empty to allow any role that meets the format rules."},
    },
    "excludedResourceGroupPatterns": {
        "type": "Array",
        "defaultValue": ["NetworkWatcherRG", "cloud-shell-storage-*", "DefaultResourceGroup-*",
                         "AzureBackupRG*", "MC_*", "databricks-rg-*"],
        "metadata": {"displayName": "Azure-generated resource group patterns",
                     "description": "Resource groups with Azure-generated names (approved exceptions). The group and everything in it are excluded. Supports 'like' wildcards."},
    },
    "managedResourceGroupPatterns": {
        "type": "Array",
        "defaultValue": ["rg-*-aksnode-*"],
        "metadata": {"displayName": "Service-managed resource group patterns",
                     "description": "Custom-named service-managed resource groups. Their contents are named by the service and excluded; the group name itself is still checked."},
    },
    "reservedSubnetNames": {
        "type": "Array",
        "defaultValue": RESERVED_SUBNETS,
        "metadata": {"displayName": "Azure-mandated subnet names",
                     "description": "Subnet names required by Azure services."},
    },
}

policy = {
    "id": f"/providers/Microsoft.Management/managementGroups/{MANAGEMENT_GROUP}/providers/Microsoft.Authorization/policyDefinitions/{NAME}",
    "name": NAME,
    "properties": {
        "description": "Enforces the Crime tenants naming convention (NamingStandardVersion 1.0): "
                       "<resource-type>-<layer[stack]>-<role>-<instance>, e.g. pgsql-dev01-hearing-01, "
                       "plus the compact, parent-relative and uniqueness-suffix formats.",
        "displayName": "CPP Resource Naming Convention Policy",
        "metadata": {"category": "General", "version": "1.0.0"},
        "mode": "All",
        "parameters": parameters,
        "policyRule": policy_rule,
        "policyType": "Custom",
    },
    "type": "Microsoft.Authorization/policyDefinitions",
}

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "policy.json")
with open(out, "w") as f:
    json.dump(policy, f, indent=2, sort_keys=True)
    f.write("\n")
print(f"wrote {out}")
