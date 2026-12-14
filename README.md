# License-Plate Cameras in Santa Clara County

**Where are Santa Clara County's automated license-plate cameras, who lives near them, and what do
police report about how the data is used and shared?**

Automated license-plate readers (ALPRs) photograph every passing car and log its plate, time and
place. Most of the county's are made by **Flock Safety**. Police use them to find stolen cars and
suspects' vehicles; civil-liberties groups worry about a searchable record of everyone's movements.
This project doesn't take a side. It measures three things:

1. **Where the cameras are:** 1,303 cameras that volunteers have mapped on OpenStreetMap.
2. **Who lives near them:** cameras matched to Census neighborhoods (block groups) by income and
   race/ethnicity.
3. **How police say the data is used:** figures and sharing lists from the agencies' own Flock
   transparency portals.

**[▶ Open the interactive dashboard](https://santa-clara-alpr.streamlit.app/)** · built with Streamlit and Plotly

![Map of license-plate cameras over neighborhood income](reports/figures/camera_map.png)

## Key findings

| | |
|---|---|
| Cameras mapped in the county | **1,303** (90% Flock Safety) |
| Residents living within 500 m (about a third of a mile) of a camera | **48%** of 1.9 million |
| …in the lowest-income fifth of neighborhoods | **68%** |
| …in the highest-income fifth | **36%** |
| Vehicles detected by police cameras in 30 days (11 agencies) | **8.4 million** |
| Most agencies one department lets search its data | **352** (Santa Clara PD), all in California |

### 1. Lower-income neighborhoods are much more likely to have a camera nearby

Neighborhoods were sorted by median household income into five groups, each with about a fifth
of the county's residents.

| Income group | Countywide | San Jose |
|---|---:|---:|
| Lowest fifth | **68%** | **77%** |
| Second | 54% | 59% |
| Middle | 43% | 54% |
| Fourth | 40% | 43% |
| Highest fifth | 36% | 33% |

*Share of residents living within 500 m of a camera.*

In San Jose, which has half of the county's mapped cameras, people in the poorest fifth of
neighborhoods are more than twice as likely to live near a camera as people in the richest fifth.

![Share of residents near a camera by income](reports/figures/near_by_income.png)

### 2. It isn't only because poorer neighborhoods are more crowded

Cameras go on busy streets, and lower-income neighborhoods tend to be denser and closer to
highways. Do those explain the gap? Mostly not:

- **Comparing neighborhoods of similar density:** the gap shows up in all three density groups. In
  the densest third, 73% of residents of the poorest neighborhoods live near a camera, against 42%
  in the richest.
- **A regression that also allows for streets, highways and city:** it controls for population
  density, street length per km², distance to a highway, and which city a neighborhood is in. The
  richest fifth is still **25 points** less likely to live near a camera than the poorest. The gap
  is 33 points before these adjustments, and the 95% interval after them is 18–32 points.

![Income gap before and after adjusting](reports/figures/income_gap.png)

This describes **who lives near cameras, not why they were put there**. Police say they place
cameras using crime and traffic data, which isn't in this analysis.

### 3. Hispanic and Black residents are the most likely to live near one

| | Countywide | San Jose |
|---|---:|---:|
| Black | 55% | 62% |
| Hispanic or Latino | 55% | 60% |
| Other or multiracial | 47% | 52% |
| Asian | 47% | 50% |
| White | 44% | 48% |

These differences are smaller than the income gap, and they largely follow it: Hispanic residents
are concentrated in the county's lower-income neighborhoods.

![Share of residents near a camera by race and ethnicity](reports/figures/near_by_group.png)

### 4. Each city makes its own choice, and the richest towns are among the most watched

Camera density ranges about 30-fold between cities:

| City | Mapped cameras | Cameras per 10,000 residents |
|---|---:|---:|
| Monte Sereno | 15 | 56 |
| Saratoga | 114 | 40 |
| Los Gatos | 47 | 15 |
| San Jose | 654 | 7 |
| Cupertino | 11 | 2 |
| Mountain View | 14 | 2 |

Some of the county's wealthiest towns have the most cameras per person. That's why the
countywide income gap is smaller than San Jose's. It's also a reminder that mapped cameras include
ones owned by **homeowners' associations and businesses**, not just police.

Mountain View is low for a different reason. It turned off its 30 Flock cameras in February 2026
after an audit found statewide and nationwide searching had been switched on without its
knowledge, and the city council then ended the contract.

![Cameras per 10,000 residents by city](reports/figures/cities.png)

### 5. Police data is shared widely, but only within California

Agencies list who may search their camera data on their transparency portals:

- **Santa Clara, Campbell, Gilroy and San Jose police** each share with **300–350** other agencies:
  city police, sheriffs, district attorneys, state agencies and campus police from across
  California.
- **286** of those agencies are on all four lists.
- **Los Gatos, Monte Sereno, Sunnyvale, Morgan Hill and Los Altos** share with 15–37.
- **None of the 1,660 listed sharing links goes outside California.** That fits state law
  (SB 34), which bars sharing plate data with out-of-state and federal agencies.

A sharing list is what an agency *declares*, though. Mountain View's case shows that the actual
system settings can differ from the list.

![Sharing lists by agency](reports/figures/sharing.png)

### 6. How much data the cameras collect

In the 30 days covered by the portal snapshot:

- **11 agencies** reported **8.4 million vehicle detections** and **202,521 hotlist alerts**.
  Hotlists are lists of plates police are looking for, such as stolen cars and Amber Alerts.
- **San Jose** accounted for **2.9 million** detections from **514 cameras**, and its officers ran
  **3,460 searches** (about 115 a day).
- San Jose's portal also lists recent cases where the cameras helped officers find stolen cars and
  robbery and domestic-violence suspects.

![Vehicles detected by agency](reports/figures/agency_usage.png)

## How "near a camera" is measured

1. Draw a 500 m circle around every mapped camera and merge them. 500 m is about a third of a mile,
   or a 6-minute walk.
2. For each of the county's 1,173 Census **block groups**, measure the share of its land inside
   those circles.
3. Multiply by the block group's population and add up by income group or race/ethnicity.

The dashboard lets you change the 500 m distance from 250 m to 1 km. The pattern holds at every
distance.

## Limitations

- **The camera map is crowdsourced.** Volunteers on the [DeFlock](https://deflock.me) project add
  cameras to OpenStreetMap when they spot them. Busy streets are probably better covered than quiet
  ones, and a few cameras may have been moved or removed (Mountain View's, for example).
- **Owners are mostly unknown.** Only about 1 in 7 mapped cameras says who operates it. Police,
  businesses and homeowners' associations all buy Flock cameras, and private owners can choose to
  share with police.
- **Residents aren't spread evenly** within a block group. Income and population are survey estimates
  with margins of error, and the Census caps median income at $250,000.
- **Exposure, not intent.** Crime rates, which police say guide placement, aren't included.
- **Portal figures are a 30-day snapshot and may not be comparable between agencies.** When San
  Jose's portal was checked on 13 December 2026, it showed 513 cameras and 6.7 million vehicles,
  more than double the snapshot a week earlier. So per-camera or per-plate rates aren't compared
  here.
- **The bootstrap intervals are, if anything, too narrow,** because neighboring block groups are
  similar to each other.

## The dashboard

The Streamlit app (`app.py`) is live at **[santa-clara-alpr.streamlit.app](https://santa-clara-alpr.streamlit.app/)**. It has five tabs:

- **Map:** every camera over neighborhood income. You can zoom to a city and filter to Flock only.
- **Neighborhoods:** the income and race/ethnicity comparisons, with a slider for what counts as
  "near".
- **Cities:** camera density and police figures by city.
- **Police data use:** portal figures, plus each agency's full sharing list.
- **Method & limits**

## How to run it

Requires Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

python -m alpr.run       # tables, figures and metrics.json in reports/
streamlit run app.py     # the dashboard, at http://localhost:8501
pytest                   # tests (synthetic data, plus headless runs of the dashboard)
```

The prepared data is in `data/`, so everything runs offline. To rebuild it from the sources
(about 200 MB of downloads, cached in `data/raw/`):

```bash
python scripts/prepare_data.py
```

### Free hosting on Streamlit Community Cloud

1. Sign in at [share.streamlit.io](https://share.streamlit.io) with this GitHub account.
2. Click **Create app**, then choose this repository, the `main` branch, and `app.py`.
3. Deploy. The app gets a public `*.streamlit.app` address.

## Project layout

```
app.py                     the Streamlit dashboard
scripts/prepare_data.py    downloads the sources and builds the small files in data/
src/alpr/
    geo.py                 shapefile reading, a local metric projection, "share of area near a camera"
    analysis.py            coverage by income, race/ethnicity and city; regression; portal tables
    plots.py               the seven static figures
    run.py                 runs everything and writes reports/
tests/                     pytest suite (a synthetic county, fake raw files, headless dashboard runs)
data/                      cameras, block groups, cities, agencies and sharing lists used here
reports/                   CSV tables, figures and metrics.json
```

See [WALKTHROUGH.md](WALKTHROUGH.md) for a step-by-step explanation of the method.

## Data and credit

- **Camera locations:** © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors,
  available under the Open Database License (ODbL). Features tagged
  `surveillance:type=ALPR`, from the [DeFlock](https://deflock.me) daily extract published by
  [deflock-data](https://github.com/flockhopper3/deflock-data). `data/cameras.csv` is a derived
  database and is shared under the same ODbL terms.
- **Police statistics and sharing lists:** Flock Safety transparency portals, from the
  [EyesOnFlock](https://eyesonflock.com) snapshot of 7 December 2026, published by deflock-data.
- **People:** U.S. Census Bureau, American Community Survey 2019–2023 5-year estimates (tables
  B01003, B19013, B03002), block groups. Public domain.
- **Outlines and roads:** U.S. Census Bureau cartographic boundary files and TIGER/Line roads, 2023.
  Public domain.
- **Map tiles in the dashboard:** © OpenStreetMap contributors, © CARTO.
- **Mountain View:** [City of Mountain View](https://www.mountainview.gov/Home/Components/News/News/1211/284)
  and [Mountain View Voice](https://www.mv-voice.com/public-safety/2026/02/02/mountain-view-police-turn-off-license-plate-cameras-after-data-sharing-breach/).

Camera data was downloaded on 13 December 2026. This project is not affiliated with or endorsed by
any of these organizations or agencies.

Author: Amit Rao
