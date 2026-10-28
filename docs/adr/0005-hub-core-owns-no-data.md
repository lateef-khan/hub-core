# Hub Core owns no database

Hub Core has no database, schema, or migrations of its own. Anything it must keep, such as Linked users, it reads and writes through a store port that the Implementation fills in. AgentCore keeps its own conversation store, and the Desk and the CRM keep their own data. We chose this over a Hub Core schema with its own migrations so that each Implementation decides where and how its data lives; the cost is that every Implementation must write the stores itself.

> Amended (owner decision, 2026-10-16): Hub Core now ships an optional package, `HubCore.EntityFrameworkCore`, with a Linked user store on Entity Framework Core (`UseEfLinkedUserStore<TContext>()`). The Implementation still owns the database, the schema name, the `DbContext` and the migrations: it maps the table into its own model with `ApplyHubCoreLinkedUsers(schema)` and creates it with its own migrations. Hub Core ships no schema of its own, no migrations and no database choice, and no other Hub Core package depends on this one; an Implementation that wants another store still writes its own `ILinkedUserStore`. We chose this over every Implementation copying the same store, which drifts, and over a Hub Core schema, which is the cost this ADR was written to avoid.

> Superseded in part by ADR 0015: the C# libraries this describes are deleted. Read its ports, packages and calls as history.
