# Walkthrough: how this project works

This explains, step by step, how the analysis goes from raw downloads to the findings in the
README. Each step names the file where the code lives.

## 1. The question, made measurable

"Who is watched by license-plate cameras?" is too vague to answer with data. This project turns it
into something countable:

> For each group of residents (an income group, or a race/ethnicity), what share of them live
> within 500 metres of a mapped license-plate camera?

500 m is roughly a third of a mile, the distance most people drive past on the way to almost
anywhere. The dashboard lets you change it, and the pattern holds from 250 m to 1 km.

## 2. Getting the data (`scripts/prepare_data.py`)

Four free sources, none needing an account or API key:

| What | Source | Why this source |
|---|---|---|
| Camera locations | OpenStreetMap via the DeFlock project's daily US extract | The only public map of license-plate cameras. Volunteers add them as they spot them. |
| Police statistics and sharing lists | Flock transparency portals, via the EyesOnFlock snapshot | Agencies publish these themselves. The snapshot has all of them in one file. |
| Population, income, race/ethnicity | Census American Community Survey 2019–2023, block groups | Block groups (about 600–3,000 people) are the smallest areas with income data. |
| Outlines and roads | Census cartographic boundary and TIGER/Line files | Official, free, and they match the ACS areas exactly. |

Two practical notes:

- **The Census API now asks for a key**, so the script reads the ACS *table-based summary files*
  instead. These are big text files covering the whole country. The script keeps only rows whose
  ID starts with `1500000US06085`: block groups (`150`) in California (`06`), Santa Clara County
  (`085`).
- **The public Overpass server**, the usual way to query OpenStreetMap, was overloaded and refused
  requests. DeFlock's daily extract has the same OpenStreetMap features and is a single download.

The script writes small, tidy files to `data/` so nothing else needs the internet.

## 3. Putting points and areas together (`src/alpr/geo.py`)

Latitude and longitude are angles, not distances. To draw a 500 m circle, the code converts
coordinates to metres using a flat projection centred on the county:

- 1° of latitude ≈ 110.6 km
- 1° of longitude ≈ 111.3 km × cos(37.25°) ≈ 88.6 km

Across a county about 100 km wide, this is accurate to well under 1%, so no projection library is
needed. A test checks it: 0.01° of latitude comes out at 1,106 m.

Census shapefiles store outer edges clockwise and holes (like a lake or an enclave) counter-clockwise.
`_shape_to_polygon` uses the *shoelace formula* to tell them apart: the sign of the area says which
way a ring goes.

## 4. The coverage measure (`src/alpr/analysis.py: add_coverage`)

1. Draw a 500 m circle around each of the 1,303 cameras.
2. Merge them into one shape (`unary_union`), so overlapping circles don't count twice.
3. For each block group, compute *area inside the shape ÷ total area*. That's `near`, from 0 to 1.
4. `near × population` estimates how many residents live near a camera.

The key assumption is that people are spread evenly within a block group. That's not exactly true,
but block groups are small, so errors in one direction tend to cancel errors in the other.

## 5. Grouping by income (`weighted_groups`)

Splitting block groups into fifths by *count* would give fifths of very different sizes, because
block groups don't all have the same population. Instead, block groups are sorted by median income
and cut where the running population total passes 20%, 40%, and so on. Each fifth then holds about
375,000 residents.

For race/ethnicity no grouping is needed. Each block group's Hispanic, White, Asian and Black
counts are weighted by its `near` value directly.

## 6. Checking for confounders (`by_density_and_income`, `income_gap`)

A *confounder* is something linked to both income and camera placement that could explain the gap
on its own. The obvious candidates:

- **Population density.** Crowded neighborhoods have more streets and more traffic.
- **Roads.** Cameras go on busy roads, and some neighborhoods are closer to highways.
- **City.** Each city decides its own camera policy.

Two checks:

1. **Like-for-like table.** Split neighborhoods into thirds by density, then compare income groups
   within each third. The gap appears in all three.
2. **Regression.** A population-weighted linear regression of `near` on the income fifth, plus:
   - log population density;
   - log street length per km² (from Census roads);
   - whether a highway is within 500 m;
   - one indicator for each city ("fixed effects"), so neighborhoods are only compared with others
     in the same city.

   The coefficient on "highest fifth" moves from −33 to −25 percentage points: smaller, but still
   large.

**Uncertainty: the bootstrap.** Rather than trust a formula, the code resamples block groups with
replacement 300 times, refits each time, and takes the middle 95% of results. Neighboring block
groups are similar, which makes the data less independent than the bootstrap assumes. So the true
intervals are probably a bit wider. The README says this.

## 7. The police portal data (`agency_usage`, `sharing_summary`)

Each Flock transparency portal reports:

- cameras;
- "vehicles detected" (30 days);
- searches;
- hotlist hits;
- the agencies allowed to search its data.

The project:

- keeps the agencies located in the county;
- counts each one's sharing list by kind of recipient;
- checks every recipient's state. All are in California, as state law SB 34 requires.

What it deliberately **doesn't** do is compute rates like "plates per camera" or "hits per 1,000
plates":

- "Vehicles detected" counts *unique* plates, so a big network that sees the same car many times
  looks less busy per camera.
- San Jose's hotlist count is far higher relative to its plates than other agencies', which
  suggests the two figures aren't counted the same way everywhere.
- San Jose's live portal showed more than double the snapshot's vehicle count a week later.

Comparing those rates would be comparing apples with oranges.

## 8. Testing (`tests/`)

The tests build a **synthetic county**: a 5 × 4 grid of square block groups where income rises from
west to east and cameras sit only in the two western columns. Because the right answers are
obvious (west fully covered, east not at all, income gap negative), the tests can check that the
code gets them. Other tests:

- **Geometry:** a 100 m circle has area π × 100²; a square with a hole reads in with the hole's
  area subtracted.
- **Data preparation:** fake ACS rows with the Census "not available" code (−666666666), a camera
  outside the county, and a sharing link to Nevada.
- **End to end:** all seven figures and tables are produced.
- **Dashboard:** it renders, the distance slider changes the coverage number, and the map filters
  work.

## 9. What this can and can't tell you

It **can** say that, among cameras on the public map, residents of lower-income neighborhoods are
much more likely to live near one. That holds even when comparing neighborhoods of similar density
and road access in the same city.

It **can't** say why. Crime reports, commercial streets, stolen-car hotspots and requests from
businesses or homeowners' associations all affect where cameras go, and none of them are in this
data. The README's findings are written to stay inside that line.
