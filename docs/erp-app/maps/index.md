# Maps

Hub ERP draws its maps with the framework's Leaflet and keeps one point for each place on the Address. Every other record
(a visit, a contractor) finds its point through its Address.

## Pages

- [Address services (`geolocation/`)](address-services.md): The Geolocation Settings page, the services that ship, and the one shape every answer is cleaned to
- [The order, and when a service fails](service-order.md): Which service is asked first, and what happens when one fails
- [Address suggestions (`geolocation/autocomplete/`)](address-suggestions.md): The list of places under every address box
- [Geocoding (`geolocation/geocoding/`)](geocoding.md): The point of each Address
- [Tiles (`maps/tiles.py`)](tiles.md): The tiles every map draws
- [The framework's Map view through the Address (`maps/map_view.py`)](map-view.md): Map Settings, and a pin at the Address of each record in a list
- [The shared map (`public/js/map/`)](shared-map.md): The map the Field Service page and the Contractor Explorer share: hover, Leaflet plugins, heat
- [The map of the jobs (Field Service)](field-service-map.md): The jobs of the Field Service page on the shared map
- [Near and distance in the Contractor Explorer](contractor-explorer.md): How the Contractor Explorer finds the contractors near a point, and their distance
- [Navigate](navigate.md): Opening the phone's map app at a point
