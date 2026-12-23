# Standalone survey HTTP API v1

The PHP site is independent of BAL. Another application can use the same HTTP interface as the [local worker](WORKER.md). Use synthetic surveys only. KMZ files contain planning previews and are unsuitable for flight. A published PNG is an approved simulation, with no claim of ground accuracy.

## Authenticate

Use the site's HTTPS `loader.php` URL. Loopback HTTP is suitable for local development. Keep a private cookie jar for the interaction. Every call has `?api=v1&action=ACTION` in the query. Every POST uses JSON with `Content-Type: application/json` and `X-CSRF-Token` set to the current token.

1. GET `session` and retain the cookie and returned `csrf` string.
2. POST `login` with the PIN as a string under `pin`. Send the token from step 1. Confirm that `authenticated` is true. Use the updated cookie and returned `csrf` for subsequent requests.
3. POST `logout` with an empty JSON object when finished. Keep the PIN, cookies and tokens out of URLs, logs and project records. After session expiry, sign in again before retrying. Use an interactive prompt or a secure host binding.

An optional integration PIN can be set in the owner dashboard. Once set it replaces the owner PIN for API sign-in and invalidates previous sessions. All callers signed into that site can see the active project list. Separate project IDs distinguish files and revisions. They do not provide per-client permissions. Keep separate installations for separate trust domains. Interactive browser sessions provide review and approval. Programmatic logins can submit results and retrieve published imagery.

## Operations

For an existing project, append `&id=PROJECT_ID` to the URL. The ID is the opaque 64-character lowercase hexadecimal string returned on creation. No ID is needed for list or create.

| Method | Action | Input and response |
| --- | --- | --- |
| GET | list | Returns `projects`, an array of summaries for the latest revisions |
| POST | create | Supply a name and options or a full synthetic survey. Returns a project |
| GET | load | Returns the project, including plan, metadata and state |
| GET | download | Append `&part=P01` or another part ID from the plan. Returns raw KMZ bytes |
| POST | upload | Supply a base64 PNG, digest and metadata. Returns the project in review |
| GET | image | Browser review only. Returns the raw PNG |
| POST | approve | Browser only. Supply the reviewed `sha256` string. Returns the published project |
| GET | published | Returns raw PNG bytes once approved. A pending project returns HTTP 403 |

A summary contains `id`, `name`, `assessment_id`, `survey_id`, `revision`, `created_at` (UTC) and `state`. A full project adds the original `survey`, a `plan` with GeoJSON `preview`, sampled `coverage` and `parts`, plus `result` and, after approval, `approved_at`. Each part has a `part_id`, archive `name`, `bytes`, `sha256`, `waypoint_count` and `estimated_seconds`. Check downloaded bytes against both size and SHA-256. The site tracks planned → review → published. Device and processing progress remain local to the worker.

### Create and retry

A short request starts from the synthetic example polygon, takeoff and camera settings. Omitted options retain defaults.

```json
{
  "name": "Synthetic hillside",
  "request_id": "example-001",
  "altitude_m": 60,
  "max_waypoints": 200,
  "battery_s": 1800,
  "interval_s": 2,
  "front_overlap": 0.8,
  "side_overlap": 0.7
}
```

Use 1–64 letters, digits, underscores or hyphens for `request_id`. Reuse it and the same parameters after a timeout. Omitting it creates a fresh identity on every request. A top-level `geometry` may replace the GeoJSON Polygon while keeping the example takeoff.

To retain the caller's own assessment, survey and revision, send only `name` and `survey`. The latter must be the complete [v1 synthetic request](../contracts/survey.json), starting with P01, planned state and no artifacts. The create request limit is 128 KiB. Matching retries return the current project. Changed input under the same identity and revision returns HTTP 409. Increment the revision for a replacement. Only the latest revision of each assessment and survey is active. Previous IDs become stale even for downloads. Old files remain in private storage.

### Submit a preview and check approval

POST to `loader.php?api=v1&action=upload&id=PROJECT_ID`. Substitute actual base64 bytes and their lowercase SHA-256 in the following shape.

```json
{
  "png": "<standard base64 without a data URI prefix>",
  "sha256": "<64 hexadecimal digits over the original PNG>",
  "metadata": {
    "crs": "EPSG:4326",
    "bounds": [147, -35, 147.003, -34.997],
    "source": "Synthetic geotagged imagery",
    "units": "RGB",
    "acquired_at": "2026-01-01T00:00:00Z",
    "uncertainty": "Uncalibrated simulation"
  }
}
```

Use a north-up exact crop. Bounds are west, south, east and north in degrees. The server checks coordinates against the survey extent, PNG framing, chunk CRCs and file digest. It cannot validate the actual location of the depicted features. The limit is 4 MiB decoded, 4096 pixels on either axis and 6,000,000 bytes for the JSON body. The result contains `bytes`, `sha256` and `metadata`. Repeat the same whole upload after interruption. An identical retry preserves the current state, including approval. Replacing content or metadata requires a new revision.

An assessor reviews the image and approves its digest through the site. Poll `load` sparingly and request `published` once the state is published. Verify the published PNG against the result digest before display. Retain provenance and withhold terrain-dependent measurements where ground elevations are unknown.

### Errors and validation

API failures include a machine-readable `code` and human-readable `message`. Resolve stale revisions, changed content, digest failures and invalid input before continuing. For a transient server failure, inspect the project before repeating a write. Keep a stable request ID for creation retries.

Run `python3 -m unittest standalone.test_api -v` from the source root with PHP and ZipArchive available. Set `PHP_BIN` if PHP is outside PATH. The tests exercise the private API module with a temporary authorized session, independently of loader authentication.

## Use from BAL or another PHP site

Copy `standalone/SurveyClient.php` from the worker ZIP into your server-side application. Set an API PIN in the owner dashboard before connecting external services. Read it from protected configuration. Choose the HTTPS URL in trusted server configuration. Do not accept it from a web form. This example uses PHP 8.1+ with cURL.

```php
require_once __DIR__.'/SurveyClient.php';
$client = new SurveyDesk\SurveyClient($configuredSurveyUrl, $privateIntegrationPin);
try {
    $project = $client->create('Training site', ['request_id'=>'bal-training-01']);
    $surveyProjectId = $project['id'];  // Persist this against the authorised assessment.
    $previewKmz = $client->download($surveyProjectId, 'P01');
} finally {
    $client->logout();
}
```

For an existing boundary use `$client->create($name, ['survey'=>$survey])` with the complete v1 request. Keep the application-specific assessment and revision mapping on your server. When polling with a new session, first enforce the calling user's access to the associated assessment, then verify the returned identity and revision before using `$client->published($surveyProjectId)`. That call returns verified PNG bytes after approval. Do not put a PIN into frontend JavaScript.

## BALMA plot preview (2.1)

BALMA opens a new tab by posting a form field named `survey` to `loader.php?app=1&balma=receive`. This unauthenticated bridge only moves inert JSON into the new tab. No CORS access or project write is granted. The tab reads it once within 30 minutes, after owner sign-in. Reopen from BALMA to resend or refresh. The authenticated planner sends a JSON POST to `loader.php?api=v1&action=plots` with its existing CSRF header. The owner browser session is required.

Supply version 1, basemap equal to the BALMA Esri World Imagery URL template, optional integer spacing (3–100 metres, default 12), and plots. Each plot has a positive integer number, optional classification and a WGS84 GeoJSON Polygon or MultiPolygon geometry. The bridge accepts up to 1 MiB, 100 plots, 1,536 vertices per polygon, 10,000 overall, within 2 km of the first vertex. The API rejects the entire request on invalid geometry. Up to 3,000 passes may be planned.

Each output plot contains polygons, ordered survey routes and matching transits in longitude/latitude. Starting with the first imported run, the planner completes one plot at a time and selects the nearest remaining endpoint by straight-line distance. Runs may be reversed. This greedy order does not guarantee minimum flight time. The first transit is empty. Each subsequent transits[i] starts at the preceding endpoint and ends at routes[i][0]. A solo plot export omits the inbound leg from another plot.

A direct transit may leave vegetation boundaries. The planner tests the whole line against all polygon holes and searches for a detour around blocking rings using offset bounding-box corners. If a survey crosses a hole, the search fails or the geometry exceeds processing limits, the planner rejects the request. These offsets do not represent safe aircraft clearance. The horizontal route planner does not check fences, buildings, trees, power lines, terrain, battery, airspace or altitude. Check takeoff, the planned return and battery changes separately.

Blue dots mark estimated photo positions every 8 m (2 seconds at 4 m/s), centred on each yellow survey pass. A short pass gets one midpoint. Turns and travel legs have no planned photos. The checkbox controls both the map overlay and the KML preview points. The review KMZ contains no shutter commands.

The KML lists numbered survey and transit lines and includes a hidden continuous LineString named Continuous route for viewers that need a single track. The KML does not trigger camera actions or fly the drone. The browser displays the same Esri tile service, fits the plot extent, and exports KML 2.2 boundaries and illustrative terrain-relative lines. A tile outage leaves vector planning available. This preview is transient and does not create a project, assign a takeoff point, check airspace or generate executable missions.

## DJI waypoint review export (2.3)

Mark the intended launch point in the vegetation view. The authenticated plots endpoint accepts an optional launch pair in longitude, latitude order. With launch supplied, it starts with the nearest run endpoint and returns outbound and inbound paths for each plot. The combined itinerary uses the first outbound leg, ordered runs and transits, and the final inbound leg. Solid blue lines show travel between survey runs, including launch and return legs. Selecting one plot omits other plots and uses that plot's own outbound and inbound legs.

The owner-only POST to `loader.php?api=v1&action=mission` uses the same body, CSRF and session as plots. Supply launch, selection (-1 for all or a zero-based index in the ordered response), height (10–120 m above takeoff) and highest (highest surface in metres relative to takeoff along the whole route, at least zero). The server rebuilds the route and rejects less than 10 m of nominal margin. This input check is not a safety recommendation. Include hills, structures, canopy, wires and uncertainties. No terrain model, legal height check or independent clearance validation is available. If the maximum surface is unknown, leave it empty.

The KMZ contains wpmz/template.kml and wpmz/waylines.wpml with WPML 1.0.2. Waypoint zero is over the marked launch point at the selected positive height. Every subsequent waypoint has that same takeoff-relative height. The final approach includes any required detour vertices, with the final hop to waypoint zero encoded as gotoFirstWaypoint. This is not a landing command. The separate KML visualises height above local ground and will differ from the KMZ on sloping terrain. The distance and duration fields include return and estimate horizontal travel at 4 m/s, excluding climb, turns, stops, wind and battery reserve.

The file is a controller review candidate. Confirm the aircraft is actually at the marked launch, verify ascent and descent separately, and inspect the full path, limits, heading, obstacle clearance, lost-link behaviour, battery, return and gimbal settings in DJI Fly. No device transfer, automatic shutter or launch is performed by Survey Desk. Split long surveys before use. A structural match does not establish firmware compatibility or safe flight.
