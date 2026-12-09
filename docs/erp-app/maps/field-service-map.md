# The map of the jobs (Field Service)

An open-jobs tab of Field Service (Today, Earlier, Later, No day planned) has a **List | Map** switch. Map shows the tab's
jobs on the shared map, a pin at each job's Address, and a tap on a pin opens the job. List or Map is in the page's
address (`?view=map`), so the back button keeps it. Done and Offers have no map: a finished job and an offer show no
address.

The job calls give each job `lat`, `lng` and `label` (the customer's name, else the job's title) beside `address`:
`phone_visit.my_visits`, `done_visits` and `get_visit` for a technician, and the same calls of `contractors/portal.py` for
a contractor user. The point is the Service Address's (a visit with none: the Customer's primary Address), read for a
whole list at once (`geolocation/geocoding/points.py`). A technician who may not read Addresses gets no point, as they get no address;
a contractor user gets the point exactly when they get the address.
