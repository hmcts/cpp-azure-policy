# CPP Resource Naming Convention Policy

Checks new Azure resource names against the
[Crime Tenants Naming Convention](https://hmcts.atlassian.net/wiki/spaces/DTSPO/pages/416776334/Crime+Tenants+Naming+Convention)
(NamingStandardVersion 1.0).

```
<resource-type>-<layer[stack]>-<role>-<instance>
```

Example: `pgsql-dev01-hearing-01` is the first PostgreSQL flexible server for the `hearing` role in DEV stack 01.

> `policy.json` is generated. Edit [`generate_policy.py`](generate_policy.py) and run
> `python3 policies/naming_convention/generate_policy.py`, then commit both files.

## Standard format

| Element | Rule | Example |
|---|---|---|
| Resource type | Approved abbreviation for the exact resource type (`namingRules`) | `pgsql` |
| Layer + stack | Approved layer code, or an allocated stack (`allowedScopes`, `multiStackLayers`). Stack `00` isn't allowed | `dev`, `dev01`, `sit01`, `nl` |
| Role | 1–8 characters, starts with a letter, lowercase letters and digits only. Use `ccp` when no specific role applies | `hearing` |
| Instance | Two digits, `01`–`99` | `01` |
| Uniqueness suffix (optional) | Only for globally unique types (`uniqueSuffix: true`): `-` plus 3 lowercase letters/digits | `kv-dev01-hearing-01-x7q` |

### Layer and stack codes

| Tenant | Codes |
|---|---|
| Non-live | `ste`, `ste01`–`ste99`, `dev`, `dev01`–`dev99`, `sit`, `sit01`, `nft`, `nft01`, `mdv` (hub), `nl` (tenant-wide) |
| Live | `prp`, `prp01`, `prd`, `prd01`, `prx`, `prx01`, `mpd` (hub), `lv` (tenant-wide) |

The policy definition holds no codes. Each assignment **must** pass its own tenant's codes in `allowedScopes` and
`multiStackLayers`, and Azure rejects an assignment that leaves them out. For example, the nonlive assignment passes:

```json
"allowedScopes": { "value": ["ste", "dev", "sit", "sit01", "nft", "nft01", "mdv", "nl"] },
"multiStackLayers": { "value": ["ste", "dev"] }
```

A new stack or layer must be added to the central register and to the assignment's `allowedScopes` before you deploy it.

## Other formats

| Format | Resource types | Example |
|---|---|---|
| Compact: no separators, optional 3-char suffix | Storage account `st`, Container Registry `cr`, Batch `ba`, Data Explorer `dec`, Analysis Services `as`, Compute Gallery `gal` | `stdev01hearing01`, `crnlccp01` |
| Parent-relative | AKS node pools: role alias plus a two-digit instance, up to 12 characters | `sys01`, `hearing01` |
| Azure-mandated | `AzureBastionSubnet`, `AzureFirewallSubnet`, `AzureFirewallManagementSubnet`, `GatewaySubnet`, `RouteServerSubnet` | `GatewaySubnet` |

For compact names, the policy checks that the name starts with the abbreviation and then an approved scope, followed
by text that starts with a letter and ends with the instance number. The role can't be separated from the rest of a
compact name, so the IaC naming module must still check it.

## Resource groups

```
rg-<layer[stack]>-<role>-<instance>
```

* The role describes the shared purpose of the resources in the group, e.g. `rg-dev01-ccp-01`.
* AKS node resource groups that you name yourself must use the `aksnode` role, e.g. `rg-dev01-aksnode-01`.
  The resources AKS creates inside them aren't checked (`managedResourceGroupPatterns`).
* Resource groups with Azure-generated names (`MC_*`, `NetworkWatcherRG`, `DefaultResourceGroup-*`, …) and their
  contents are approved exceptions (`excludedResourceGroupPatterns`).

## Not checked by this policy

* Resource types that aren't listed, including DNS zones, role assignments, storage `default` child resources and
  gallery image versions (section 5.3). To add a type, add it to `STANDARD_RULES` or `COMPACT_RULES` in
  `generate_policy.py`.
* Kind-specific abbreviations: `Microsoft.Web/sites` accepts `app` or `func`, and Cognitive Services accepts `oai`
  or `ais`, whatever the kind.
* Membership of the role register. Leave `allowedRoles` empty, or set it on an assignment to enforce registered roles.
* Instance allocation and uniqueness, region tags, VM computer names, VMSS prefixes, and action group short names.
  These belong in the IaC naming module and CI checks (section 8.3).

## Effect and rollout

Assignments start in `Audit`. Following section 8.3, review the non-compliant results, exempt legacy resources
(they're grandfathered and aren't recreated just to rename them), and then switch to `Deny`. Deny blocks updates
as well as creates, so any existing non-compliant resource that still gets updated needs a policy exemption first.

## Exceptions

Add the scope to `notScopes` in the relevant `assign.naming_convention.json`, or create a policy exemption.
Record the exception in the central exception register.

## Check compliance

In the [Azure portal Policy page](https://portal.azure.com/#view/Microsoft_Azure_Policy/PolicyMenuBlade/~/Overview),
search for **CPP Naming Convention Policy - (nonlive)**.
