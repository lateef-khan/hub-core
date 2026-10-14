# Hub Core owns no database

Hub Core has no database, schema, or migrations of its own. Anything it must keep, such as Linked users, it reads and writes through a store port that the Implementation fills in. AgentCore keeps its own conversation store, and the Desk and the CRM keep their own data. We chose this over a Hub Core schema with its own migrations so that each Implementation decides where and how its data lives; the cost is that every Implementation must write the stores itself.
