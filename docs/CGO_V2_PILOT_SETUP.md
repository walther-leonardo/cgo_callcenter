# November 2026 business pilot inputs

Provide business configuration in a local file, outside Git, for example
`instances/pilot-inputs/business.md`. A text document or spreadsheet is sufficient.
Do not include passwords, tokens, customer contact details or browser profile contents.
Unknown values should stay blank; they will not be inferred.

1. Agents: display name, authorized units (Autos/Motos), dated primary-unit assignments covering
   November 2026. Include the assignment effective date and any changes during the pilot.
2. Source creator mapping for each agent: exact ClearMechanic/Databricks author label or stable
   ID; Motos imported author uses `legacy-name:<original name>`, new app appointments use their
   actual stable user ID. CloudTalk stable agent ID is preferred, otherwise exact source name.
   Include validity dates. One person may have several explicitly approved source identifiers.
3. Workshops: business display name and unit, actual Databricks workshop identifier for Autos,
   TiDB branch ID for Motos, validity dates. Existing verified TiDB branch IDs: 1 PAN, 2 SM,
   3 SM_MML, 4 SUR. Confirm which constitute the pilot; do not infer workshop membership.
4. November targets: agent, primary unit, original monthly target. Approved reductions, holidays,
   absences, closures or support reductions need dates, fraction/percentage and approval reason.
5. November commission policies: explicit base incentive per unit and eligible service categories;
   confirm the existing legacy formula or supply an approved expression. Half-even applies.
   Missing/zero adjusted targets stay pending under D81; no real policy is activated by a template.

This configuration enables isolated November source ingestion, agent attribution, effectiveness
parity and financial simulation. January onward initialization follows only after pilot acceptance.
Actual source observation times come from collection, never guessed from file modification time.

Authentication is separate: keep the existing ignored TiDB D79 and Databricks endpoint files.
ClearMechanic/CloudTalk use separate V2 browser profiles with interactive host sign-in when ready;
never send credentials in chat or copy a writable production authentication profile.
