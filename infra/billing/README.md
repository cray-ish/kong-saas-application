# Konnect Metering & Billing

The gateways **meter**: from act 6, each API call and each LLM call becomes a usage event in Konnect, with the caller's
Keycloak client ID as the subject. Konnect Metering & Billing **prices** those events and builds the invoices. Its
catalog is what these scripts manage, from the `billing` section of [`infra/tripnest.yaml`](../tripnest.yaml):

```
meters ──► features ──► plans (price list, versioned) ──► subscriptions ◄── customers (key = client ID = event subject)
                                                                │
                                                             invoices (made by Konnect)
```

Neither the Konnect Terraform provider (3.30) nor `kongctl` (1.29) supports these objects, so each type has a script
that calls Konnect's API with curl. The catalog doesn't follow the acts: create it once, because the usage history and
invoices hang off it.

```bash
make billing            # = billing.sh apply: create or update everything, in dependency order (safe to re-run)
make billing-status     # what exists, what's missing or out of date, and each customer's invoices
make billing-archive    # stop selling the plans; current subscribers keep running
make billing-destroy    # tear it all down (asks first)
```

## The scripts

| Script | Commands | Notes |
|---|---|---|
| `meters.sh` | apply · status · destroy | Name, description and dimensions update in place. Event type, aggregation and value property can't be changed in Konnect: apply says so. Konnect refuses to delete a meter a feature uses (409). |
| `features.sh` | apply · status · destroy | Konnect can't change a feature's name or meter: apply says to re-create it. |
| `plans.sh` | apply · status · archive · destroy | A published plan can't be edited. A price change publishes version N+1, and Konnect archives the previous one. `archive` stops new subscriptions; `destroy` archives, then deletes every version. |
| `customers.sh` | apply · status · destroy | Upserted, with the client ID as the usage subject. Konnect refuses to delete a customer with an invoice that isn't final (see below). |
| `subscriptions.sh` | apply · status · cancel | No delete in Konnect, only cancel. apply subscribes, moves a customer to another plan (`change`), or to its plan's latest version (`migrate`). Changes are immediate; `--at-period-end` schedules them. |
| `invoices.sh` | status · discard | Never creates or edits invoices. `discard` deletes **draft** invoices only. Issued and paid invoices are billing history and are never touched. |
| `billing.sh` | apply · status · archive · destroy | Runs the others in order. |

All of them read `KONNECT_TOKEN` from the environment or `infra/.env`, and talk to `billing.api` (this org: `sg`). They
need bash, curl, jq and python3 with PyYAML. Every object they create is labelled `managed_by: tripnest-billing`,
with `config_sha` set to a hash of its settings. `apply` uses the hash to see what changed, and `destroy` never touches
objects created by hand in Konnect.

## Deleting, archiving, cancelling

`billing.sh destroy` runs in reverse dependency order, and each step is safe to repeat:

1. **Cancel** the subscriptions (immediately, or at the end of the period with `--at-period-end`).
2. **Discard draft invoices**: the final usage invoice of a cancelled subscription starts as a draft.
3. **Delete** the customers.
4. **Archive, then delete** every plan version.
5. **Delete** the features, then the meters.

What Konnect keeps, by design:

- **Issued and paid invoices** stay. The API has no call to void an issued invoice or mark it uncollectible; that's in
  the Konnect UI.
- **A customer whose last usage is still being collected**: Konnect invoices on the billing profile's schedule (the
  default sandbox profile runs hourly), so right after a cancellation the customer has a "gathering" invoice that
  blocks its deletion. `destroy` says so; run it again later.
- **Usage events** already received.
- **Plan version numbers**: a plan created again with the same key continues the numbering.

## Verified against Konnect (`sg`)

- **Create and re-run**: everything created on the first run; a second run changes nothing.
- **Price change**: a new Premium version was published, the old one archived by Konnect, and the subscribers migrated.
- **Plan change**: GlobeTrotter moved from Free to Premium immediately.
- **Protection**: deleting a meter a feature uses was refused with a 409, and reported.
- **Teardown**: subscriptions cancelled and draft invoices discarded; customers deleted, or reported as still
  gathering; plans, features and meters deleted. Re-creating everything with the same keys works.
- **Metering end to end**: events in the exact shape the gateways send were counted by the meters, one API call for
  `skyhigh-travel` on `flights`, and 100 + 17 tokens for `deepseek-flash` by direction.

To bill real traffic, the gateways need `TRIPNEST_KONNECT_METERING_TOKEN` in `infra/.env`: a Konnect token allowed to
ingest usage events. Restart both data planes after adding it, then go to act 6.
