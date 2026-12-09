# Navigate

**Navigate** on a job of Field Service opens the phone's own map app, not one Hub Core names. The page builds the link
when the person taps, from the job's point (`lat`, `lng`, `label`), else its address text
(`frontend/src/pages/field_service/lib/navigate.js`):

| Device | Link | What opens |
| --- | --- | --- |
| Android | `geo:0,0?q=<lat>,<lng>(<label>)` | The default map app, or the phone asks which one |
| iPhone, iPad, Mac | `https://maps.apple.com/directions?destination=<lat>,<lng>` | Apple Maps, or the person's Navigation default where iOS has one (the EU from iOS 18.4, Japan from iOS 26.2) |
| Any other computer | Google's web directions (`maps_url`), in a new tab | The browser |

The device comes from the browser's User-Agent. On Android, `geo:` opens the place, and the person taps Directions. An
iPhone in a country with no Navigation default always gets Apple Maps: iOS gives a web page no way to know another
choice there.
