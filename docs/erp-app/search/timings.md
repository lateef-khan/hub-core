# Timings

Measured on a large site (MariaDB 11.8, about 470,000 Serial Nos, about 500 Customers), each the best of two or three runs.

| Search | Before | With the rule |
| --- | --- | --- |
| A Serial No box, "Pick a serial" | 4.9 to 5.5 s: every field contains the text, sorted by relevance, the whole table read from disk | 0.8 to 2.0 ms: the number from its start, the primary key |
| A list's one search box | – | its one read of Global Search, 500 rows at most and no order: about 10 ms with 3.8 million Global Search rows; it stops at 1 s |
| A Warranty Coverage box (54,460 coverages) | 78 to 90 ms: every search field contains the text | not measured: the number and the serial from their start, both on an index |
| The Item searches (31,000 Items): Item Explorer, Register a serial, the BOM picker | 16 to 112 ms: the code and the name contain the text, the whole table | not measured: the Item Search Index, then the Items it gives on the primary key |
| Ctrl+K (Global Search) | 10 to 240 ms | – |

The empty tables of that site (Task, Issue, Warranty Claim, RMA, the orders) were not timed. Their cost grows with use, which a
rule keeps on an index.

The database's memory cache matters as much as the indexes: a read that no index serves goes to disk when the table does not
fit in it. The template gives MariaDB 1 GB (`ERPNEXT_DB_BUFFER_POOL_SIZE`).
