"""Interactive dashboard: license-plate cameras in Santa Clara County.

Run locally with:  streamlit run app.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from alpr import analysis as A  # noqa: E402
from alpr.geo import read_geojson  # noqa: E402

DATA = ROOT / "data"
REPO = "https://github.com/amitbrao/santa-clara-alpr-cameras"
CAMERA = "#c92a2a"
COUNTY = "#1c7ed6"
SAN_JOSE = "#e8590c"

st.set_page_config(page_title="License-Plate Cameras in Santa Clara County", page_icon="📷",
                   layout="wide")


# --- data ------------------------------------------------------------------

@st.cache_data
def load_static():
    cameras = A.load_cameras(DATA / "cameras.csv")
    agencies = pd.read_csv(DATA / "agencies.csv")
    sharing = pd.read_csv(DATA / "sharing.csv", keep_default_na=False)
    cities = read_geojson(DATA / "cities.geojson")
    city_area = pd.Series({p["city"]: p["land_km2"] for p, _ in cities})
    bg_geojson = json.loads((DATA / "block_groups.geojson").read_text())
    city_geojson = json.loads((DATA / "cities.geojson").read_text())
    sources = json.loads((DATA / "sources.json").read_text())
    return cameras, agencies, sharing, city_area, bg_geojson, city_geojson, sources


@st.cache_resource
def load_geoms():
    return A.load_block_groups(DATA / "block_groups.geojson")


@st.cache_data
def coverage(radius: int) -> pd.DataFrame:
    bg, geoms = load_geoms()
    cameras = load_static()[0]
    return A.add_coverage(bg, geoms, cameras, radius)


@st.cache_data
def gap(radius: int) -> pd.DataFrame:
    return A.income_gap(coverage(radius), n_boot=200)


cameras, agencies, sharing, city_area, bg_geojson, city_geojson, sources = load_static()

# --- sidebar ---------------------------------------------------------------

st.sidebar.header("Settings")
radius = st.sidebar.slider(
    "What counts as \"near\" a camera (metres)", 250, 1000, A.RADIUS_M, step=50,
    help="500 m is about a third of a mile, or a 6-minute walk.")
st.sidebar.caption(f"{radius} m ≈ {radius / 1609:.2f} miles")
st.sidebar.markdown("---")
st.sidebar.markdown(f"[Code and data on GitHub]({REPO})")
st.sidebar.caption(
    f"Cameras: OpenStreetMap via DeFlock, downloaded {sources['cameras_file_downloaded']}. "
    f"Police portal snapshot: {sources['portal_snapshot_generated']}. "
    "People: Census ACS 2019–2023.")

bg = coverage(radius)
inc = A.by_income(bg)
county_inc = inc[inc["area"] == "Santa Clara County"].set_index("income_fifth")

# --- header ----------------------------------------------------------------

st.title("📷 Who lives near Santa Clara County's license-plate cameras?")
st.markdown(
    "Automated license-plate readers (mostly **Flock Safety** cameras) photograph every passing "
    "car and record its plate, time and place. This dashboard maps the cameras that volunteers "
    "have recorded on OpenStreetMap, asks **which neighborhoods live closest to them**, and "
    "shows what police agencies report about **how the data is used and shared**.")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Cameras mapped", f"{len(cameras):,}",
          f"{(cameras['brand'] == 'Flock Safety').mean():.0%} Flock Safety", delta_color="off",
          delta_arrow="off")
c2.metric(f"Live within {radius} m", f"{A.share_near(bg):.0f}%",
          f"of {bg['population'].sum() / 1e6:.1f} million", delta_color="off", delta_arrow="off")
c3.metric("Lowest-income fifth", f"{county_inc.loc[1, 'pct_near_camera']:.0f}% nearby",
          f"vs {county_inc.loc[5, 'pct_near_camera']:.0f}% of the highest",
          delta_color="off", delta_arrow="off")
c4.metric("Widest sharing list", f"{agencies['shares_with'].max():,}",
          "agencies, all in California", delta_color="off", delta_arrow="off")

tab_map, tab_people, tab_cities, tab_police, tab_method = st.tabs(
    ["🗺️ Map", "🏘️ Neighborhoods", "🏙️ Cities", "🚓 Police data use", "🔍 Method & limits"])

# --- map -------------------------------------------------------------------

with tab_map:
    left, right = st.columns([3, 1])
    with right:
        shade = st.radio("Shade neighborhoods by",
                         ["Median household income", "Share of land near a camera", "Nothing"])
        city_choice = st.selectbox("Zoom to", ["Whole county"] + sorted(city_area.index))
        flock_only = st.checkbox("Flock Safety cameras only", value=False)
    shown = cameras[cameras["brand"] == "Flock Safety"] if flock_only else cameras
    if city_choice == "Whole county":
        center, zoom = {"lat": 37.22, "lon": -121.84}, 8.9
    else:
        sel = shown[shown["city"] == city_choice]
        pts = sel if len(sel) else cameras[cameras["city"] == city_choice]
        center = ({"lat": pts["lat"].mean(), "lon": pts["lon"].mean()} if len(pts)
                  else {"lat": 37.30, "lon": -121.92})
        zoom = 11.5

    fig = go.Figure()
    if shade != "Nothing":
        col = "median_income" if shade.startswith("Median") else "near"
        vals = bg[col] if col == "median_income" else bg[col] * 100
        fig.add_trace(go.Choroplethmap(
            geojson=bg_geojson, locations=bg["geoid"], featureidkey="properties.geoid", z=vals,
            colorscale="Greys" if col == "median_income" else "Blues",
            zmin=vals.quantile(0.02), zmax=vals.quantile(0.98), marker_opacity=0.35,
            marker_line_width=0,
            colorbar=dict(title="Income ($)" if col == "median_income" else "% near", x=0.0,
                          len=0.5, thickness=12),
            customdata=bg[["city", "population", "median_income"]],
            hovertemplate="%{customdata[0]}<br>%{customdata[1]:,} residents<br>"
                          "median income $%{customdata[2]:,.0f}<extra></extra>"))
    fig.add_trace(go.Scattermap(
        lat=shown["lat"], lon=shown["lon"], mode="markers",
        marker=dict(size=5 if city_choice == "Whole county" else 9, color=CAMERA, opacity=0.85),
        customdata=shown[["brand", "operator", "city", "osm_last_edit"]],
        hovertemplate="<b>%{customdata[0]}</b><br>operator: %{customdata[1]}<br>"
                      "%{customdata[2]}<br>last mapped %{customdata[3]}<extra></extra>",
        name="Camera"))
    fig.update_layout(
        map=dict(style="carto-positron", center=center, zoom=zoom,
                 layers=[dict(source=city_geojson, type="line", color="#495057", line_width=1)]),
        height=640, margin=dict(l=0, r=0, t=0, b=0), showlegend=False)
    with left:
        st.plotly_chart(fig, width="stretch")
        st.caption(f"Showing {len(shown):,} cameras. Hover for details. Camera locations "
                   "© OpenStreetMap contributors, mapped by volunteers; a few may be missing, "
                   "moved or already removed.")

# --- neighborhoods ---------------------------------------------------------

with tab_people:
    st.subheader("Lower-income neighborhoods are much more likely to have a camera nearby")
    st.markdown(
        f"Neighborhoods (Census block groups) are sorted by median household income into five "
        f"groups, each holding about a fifth of residents. Bars show the share of residents who "
        f"live within **{radius} m** of a mapped camera.")
    fig = px.bar(inc, x="label", y="pct_near_camera", color="area", barmode="group",
                 color_discrete_map={"Santa Clara County": COUNTY, "San Jose": SAN_JOSE},
                 text=inc["pct_near_camera"].map("{:.0f}%".format),
                 hover_data={"income_range": True, "residents": ":,", "label": False},
                 labels={"label": "Income group", "pct_near_camera": "% of residents near a camera",
                         "area": ""})
    fig.update_layout(yaxis_range=[0, 100], height=420, legend=dict(orientation="h", y=1.08))
    st.plotly_chart(fig, width="stretch")

    a, b = st.columns(2)
    with a:
        st.markdown("**By race and ethnicity**")
        grp = A.by_group(bg)
        fig = px.bar(grp, y="group", x="pct_near_camera", color="area", barmode="group",
                     orientation="h",
                     color_discrete_map={"Santa Clara County": COUNTY, "San Jose": SAN_JOSE},
                     text=grp["pct_near_camera"].map("{:.0f}%".format),
                     category_orders={"group": grp[grp["area"] == "Santa Clara County"]
                                      .sort_values("pct_near_camera", ascending=False)["group"].tolist()},
                     labels={"group": "", "pct_near_camera": "% near a camera", "area": ""})
        fig.update_layout(height=380, legend=dict(orientation="h", y=1.12))
        st.plotly_chart(fig, width="stretch")
    with b:
        st.markdown("**Is it just because poorer areas are more crowded?**")
        st.caption("Share of residents near a camera by income fifth (columns), comparing "
                   "neighborhoods of similar population density (rows). The gap is there in every row.")
        table = A.by_density_and_income(bg)
        table.columns = ["Lowest", "2nd", "Middle", "4th", "Highest"][: len(table.columns)]
        table.index = [i.replace(" third", "") for i in table.index]
        st.dataframe(table.style.format("{:.0f}%").background_gradient(cmap="Reds", axis=None),
                     width="stretch")

    st.markdown("**After allowing for density, street network, highways and city**")
    g = gap(radius)
    fig = go.Figure()
    for model, label, color in [("raw", "Income only", "#868e96"),
                                ("adjusted", "Adjusted for density, streets, highways and city", COUNTY)]:
        d = g[g["model"] == model]
        fig.add_trace(go.Scatter(
            x=d["points_vs_lowest"], y=d["label"], mode="markers", name=label,
            marker=dict(size=10, color=color),
            error_x=dict(type="data", symmetric=False, array=d["ci_high"] - d["points_vs_lowest"],
                         arrayminus=d["points_vs_lowest"] - d["ci_low"])))
    fig.add_vline(x=0, line_color="#212529")
    fig.update_layout(height=320, xaxis_title="Percentage points fewer residents near a camera "
                      "than the lowest-income fifth", legend=dict(orientation="h", y=1.15),
                      yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig, width="stretch")
    st.caption("Population-weighted regression on block groups, with 95% bootstrap intervals. "
               "This shows who lives near cameras, not why cameras were put there: crime "
               "reports and busy commercial streets, which aren't in this data, also shape "
               "where cameras go.")

# --- cities ----------------------------------------------------------------

with tab_cities:
    cities_table = A.by_city(bg, cameras, agencies, city_area)
    st.subheader("Each city decides for itself")
    d = cities_table[cities_table["city"] != "Unincorporated"].sort_values("cameras_per_10k_residents")
    fig = px.bar(d, x="cameras_per_10k_residents", y="city", orientation="h",
                 color_discrete_sequence=[CAMERA],
                 hover_data={"cameras_mapped": True, "pct_near_camera": ":.0f", "residents": ":,"},
                 labels={"cameras_per_10k_residents": "Mapped cameras per 10,000 residents",
                         "city": "", "pct_near_camera": "% near a camera",
                         "cameras_mapped": "cameras"})
    fig.update_layout(height=520)
    st.plotly_chart(fig, width="stretch")
    st.dataframe(cities_table.rename(columns={
        "city": "City", "residents": "Residents", "cameras_mapped": "Cameras mapped",
        "land_km2": "Land (km²)", "cameras_per_10k_residents": "Per 10k residents",
        "pct_near_camera": "% near a camera", "portal_cameras": "Police portal: cameras",
        "plates_30d": "Plates read (30 days)", "hotlist_hits_30d": "Hotlist hits (30 days)",
        "shares_with": "Shares data with"}), width="stretch", hide_index=True)
    st.caption(
        "Mapped counts include cameras owned by businesses and homeowners' associations, which "
        "is why some cities show more mapped cameras than their police report. Saratoga, "
        "Cupertino and Los Altos Hills are policed by the County Sheriff. Mountain View turned "
        "its Flock cameras off in February 2026 and ended the contract.")

# --- police data use -------------------------------------------------------

with tab_police:
    st.subheader("What police agencies report")
    st.markdown(
        "Agencies that use Flock publish a *transparency portal* with 30-day statistics and the "
        "list of other agencies allowed to search their data. These figures come from a "
        f"snapshot of those portals taken on **{sources['portal_snapshot_generated']}**.")
    usage = A.agency_usage(agencies)
    fig = px.bar(usage.sort_values("plates_30d"), x="plates_30d", y="agency", orientation="h",
                 color_discrete_sequence=[COUNTY],
                 hover_data={"portal_cameras": True, "searches_30d": ":,", "hotlist_hits_30d": ":,"},
                 labels={"plates_30d": "Vehicles detected, last 30 days", "agency": "",
                         "portal_cameras": "cameras", "searches_30d": "searches",
                         "hotlist_hits_30d": "hotlist hits"})
    fig.update_layout(height=430)
    st.plotly_chart(fig, width="stretch")

    st.markdown("**Who can search each agency's data?**")
    share = A.sharing_summary(sharing, agencies)
    long = share.melt(id_vars="agency", value_vars=[c for c in share.columns
                                                     if c not in ("agency", "total", "outside_california")],
                      var_name="Recipient", value_name="count")
    fig = px.bar(long, x="count", y="agency", color="Recipient", orientation="h",
                 category_orders={"agency": share.sort_values("total", ascending=False)["agency"].tolist()},
                 color_discrete_map={"City police": "#1c7ed6", "Sheriff": "#74c0fc",
                                     "University or school police": "#ffa94d",
                                     "Other (state, DA, task force…)": "#adb5bd"},
                 labels={"count": "Agencies granted access", "agency": "", "Recipient": ""})
    fig.update_layout(height=470, legend=dict(orientation="h", y=-0.18))
    st.plotly_chart(fig, width="stretch")
    st.caption(
        "Every recipient listed is a California agency, as state law (SB 34) requires. But a list "
        "is what an agency declares: Mountain View's 2026 audit found statewide and even "
        "nationwide search had been switched on for its cameras without its knowledge.")

    pick = st.selectbox("See one agency's full sharing list",
                        share["agency"].tolist())
    agency_id = agencies.loc[agencies["agency"] == pick, "agency_id"].iloc[0]
    lst = sharing[sharing["agency_id"] == agency_id][["recipient", "recipient_type"]]
    st.dataframe(lst.rename(columns={"recipient": "Agency", "recipient_type": "Type"}),
                 width="stretch", hide_index=True, height=300)

# --- method ----------------------------------------------------------------

with tab_method:
    st.markdown(f"""
### How "near a camera" is measured
1. Draw a circle of **{radius} m** around every mapped camera and merge them.
2. For each Census **block group** (a neighborhood of roughly 600–3,000 people), measure the
   share of its land inside those circles.
3. Multiply by the block group's residents, assuming they're spread evenly across it, and add up
   by income group or race/ethnicity.

### Data
- **Cameras:** OpenStreetMap features tagged `surveillance:type=ALPR`, from the
  [DeFlock](https://deflock.me) project's daily extract. © OpenStreetMap contributors, ODbL.
- **Police statistics and sharing lists:** Flock transparency portals, from the
  [EyesOnFlock](https://eyesonflock.com) snapshot published by
  [deflock-data](https://github.com/flockhopper3/deflock-data).
- **People:** U.S. Census Bureau, American Community Survey 2019–2023 (5-year), block groups.
- **Outlines and roads:** U.S. Census Bureau cartographic boundary and TIGER/Line files.

### Limits
- **The map is crowdsourced.** Volunteers add cameras when they spot them, so busy streets are
  probably better covered than quiet ones, and a few cameras may have been removed since.
- **Who owns each camera is usually unknown.** Many are police cameras; others belong to
  businesses or homeowners' associations, which can choose to share with police.
- **Residents aren't spread evenly** inside a block group, and income and population are survey
  estimates with margins of error.
- **This describes exposure, not intent.** Police say they place cameras using crime and traffic
  data, which isn't included here.
- **Portal numbers aren't fully comparable** between agencies, and are only a 30-day window.
""")
