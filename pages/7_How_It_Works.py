"""
How it works: the scheduling and site-planning algorithms, replayed step by
step on instances small enough to read, plus a running-time benchmark.

Three tabs:
    Scheduling     the cost matrix of a random waitlist, with the greedy
                   scheduler's choices added one decision at a time and the
                   optimal (Hungarian) assignment beside them.
    Site planning  farthest-first k-center, one new site per step, compared
                   with the exact optimum found by trying every set of sites.
    Running time   both schedulers timed on growing inputs, with the growth
                   exponent fitted on a log-log scale.

Everything runs on random instances from demo.py with a seed the user can
change, so any picture on this page can be reproduced exactly.

Author: Ian DeGonia
"""

import sys
from pathlib import Path

# Streamlit runs this file directly, so src/ is added to the path by hand.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import pydeck as pdk  # noqa: E402
import streamlit as st  # noqa: E402

from healthcare_access import demo, ui  # noqa: E402
from healthcare_access.algorithms import farthest_first  # noqa: E402
from healthcare_access.algorithms.access_gaps import nearest_distances  # noqa: E402
from healthcare_access.algorithms.cost import urgency_weight  # noqa: E402

ui.page("How the algorithms work",
        "Watch the schedulers and the site planner make their choices on small random "
        "examples, then time them on bigger ones. Change the seed for a new example.")

tab_sched, tab_sites, tab_time = st.tabs(["Scheduling", "Site planning", "Running time"])

# ---------------------------------------------------------------------------
# Scheduling: greedy, one decision at a time, against the optimal assignment.
# ---------------------------------------------------------------------------
with tab_sched:
    st.markdown(
        "Each cell is the cost of giving a patient a slot: urgency weight times hours "
        "waited, plus 0.5 per km traveled. Gray cells are impossible (wrong insurance or "
        "specialty, or the slot is before the patient can come). Greedy goes down the rows "
        "from most to least urgent and takes the cheapest free cell in each. The optimal "
        "schedule minimizes the total over all rows at once.")
    c1, c2, c3 = st.columns(3)
    n = c1.slider("Patients", 4, 9, 7)
    m = c2.slider("Open slots", 3, 12, 7)
    # Seed 20 is a case where greedy's first choices cost a later patient a lot.
    seed = c3.number_input("Seed", 0, 9999, 20, key="sched_seed")

    patients, slots, providers = demo.schedule_instance(n, m, int(seed))
    replay = demo.replay_schedule(patients, slots, providers)
    order = [i for i, _, _ in replay.steps]          # rows in the order greedy visits them

    step = st.slider("Greedy step", 0, len(order), len(order),
                     help="0 shows the empty matrix; each step makes one more greedy decision.")
    show_opt = st.toggle("Show the optimal assignment", value=True)

    # One row per cell. Rows are listed in greedy's visiting order so the
    # decisions run top to bottom.
    taken_by = {}   # slot index -> patient index, for the decisions made so far
    for i, j, _ in replay.steps[:step]:
        if j is not None:
            taken_by[j] = i
    cells = []
    for i in order:
        p = patients[i]
        for j, s in enumerate(slots):
            c = replay.cost[i][j]
            cells.append({
                "patient": f"{p.patient_id} (urgency {p.urgency})", "slot": s.slot_id,
                "when": s.start.strftime("%a %H%M"), "cost": c,
                "label": "–" if c is None else f"{c:.0f}",
                "greedy": taken_by.get(j) == i,
                "optimal": show_opt and replay.optimal[i] == j,
            })
    grid = pd.DataFrame(cells)
    # Dark cells get white numbers; "dark" is the top 40% of this matrix's costs.
    top = grid["cost"].max() if grid["cost"].notna().any() else 0
    grid["dark"] = grid["cost"].fillna(0) > 0.6 * top
    y_order = list(dict.fromkeys(grid["patient"]))
    x_order = [s.slot_id for s in slots]
    base = alt.Chart(grid).encode(
        x=alt.X("slot:N", sort=x_order, title="Open slot (in time order)",
                axis=alt.Axis(labelAngle=0)),
        y=alt.Y("patient:N", sort=y_order, title=None))
    # Impossible cells (shown with a dash) get their own pale layer: Altair drops rows whose color
    # value is missing, so they can't share the cost-colored layer.
    blocked = base.transform_filter("datum.cost === null").mark_rect(
        stroke="white", strokeWidth=2, color="#F1F3F2").encode(
        tooltip=["patient", "slot", "when"])
    heat = base.transform_filter("datum.cost !== null").mark_rect(
        stroke="white", strokeWidth=2).encode(
        color=alt.Color("cost:Q", title="Cost", scale=alt.Scale(range=["#D4E7DF", ui.SPRUCE])),
        tooltip=["patient", "slot", "when", alt.Tooltip("cost:Q", format=".1f")])
    text = base.mark_text(fontSize=12).encode(
        text="label:N",
        color=alt.condition("datum.dark", alt.value("white"), alt.value(ui.INK)))
    picked = base.transform_filter("datum.greedy").mark_rect(
        fill=None, stroke=ui.HARBOR, strokeWidth=3)
    best = base.transform_filter("datum.optimal").mark_point(
        shape="circle", size=520, color=ui.AMBER, strokeWidth=2.5, filled=False)
    ui.legend([("Greedy's choices so far", ui.HARBOR)]
              + ([("Optimal assignment", ui.AMBER)] if show_opt else []))
    st.altair_chart((blocked + heat + text + picked + best).properties(height=48 * n + 40),
                    width="stretch")

    # Plain-language account of the latest decision.
    if step == 0:
        st.info("Greedy will visit the rows top to bottom: most urgent first, then whoever "
                "has been waiting longest. Move the slider to make the first decision.")
    else:
        i, j, c = replay.steps[step - 1]
        p = patients[i]
        if j is None:
            st.info(f"Step {step}: {p.patient_id} has no feasible slot left, so they stay on "
                    f"the waitlist at a penalty of {replay.penalties[i]:.0f}.")
        else:
            st.info(f"Step {step}: {p.patient_id} (urgency {p.urgency}, weight "
                    f"{urgency_weight(p.urgency):g}) takes {slots[j].slot_id}, the cheapest "
                    f"slot still free, at cost {c:.1f}.")

    if step == len(order):
        gap = replay.greedy_total - replay.optimal_total
        ui.figures([
            (f"{replay.greedy_total:,.0f}", "greedy total cost", "harbor"),
            (f"{replay.optimal_total:,.0f}", "optimal total cost", "amber"),
            (f"{gap / replay.optimal_total:.1%}" if replay.optimal_total else "0%",
             "extra cost of greedy"),
        ])
        differ = [i for i in order if replay.greedy[i] != replay.optimal[i]]
        if differ:
            name = lambda j: "waitlist" if j is None else slots[j].slot_id  # noqa: E731
            st.markdown("**Where they disagree**")
            st.dataframe(pd.DataFrame([{
                "Patient": patients[i].patient_id, "Urgency": patients[i].urgency,
                "Greedy": name(replay.greedy[i]), "Optimal": name(replay.optimal[i]),
            } for i in differ]), hide_index=True)
            st.caption("Greedy never revisits a choice, so a slot taken early can force a "
                       "later patient into a much worse one. The optimal schedule gives up a "
                       "little on some patients to save more on others.")
        else:
            st.success("On this example greedy happens to find the optimal schedule. Try "
                       "another seed.")

# ---------------------------------------------------------------------------
# Site planning: farthest-first k-center, one site per step, vs the optimum.
# ---------------------------------------------------------------------------
with tab_sites:
    st.markdown(
        "The planner opens a site at whichever patient is currently farthest from every open "
        "site, then repeats. The worst trip after k steps is never more than twice the best "
        "possible with k sites. On an example this small the best possible can be found by "
        "trying every set of k patient locations, so the page shows both.")
    c1, c2, c3 = st.columns(3)
    n_pts = c1.slider("Patients", 8, 25, 18)
    k = c2.slider("Sites", 1, 4, 3)
    seed2 = c3.number_input("Seed", 0, 9999, 3, key="site_seed")
    points = demo.random_points(n_pts, int(seed2))
    plan = farthest_first(points, [], k)
    step2 = st.slider("Planner step", 1, len(plan.sites), len(plan.sites))

    centers = [points[i] for i in plan.sites[:step2]]
    dist = nearest_distances(points, centers)
    radius = max(dist)
    far = max(range(n_pts), key=lambda i: (dist[i], -i))   # the next site, as the planner picks it

    @st.cache_data
    def exact(points_, k_):
        return demo.optimal_k_center(points_, k_)

    opt_r, opt_set = exact(tuple(points), step2)
    ui.figures([
        (f"{radius:.1f} km", f"longest trip with {step2} site(s)", "amber"),
        (f"{opt_r:.1f} km", "best possible (every set tried)", "harbor"),
        (f"{radius / opt_r:.2f}" if opt_r else "1.00", "ratio (guaranteed at most 2)"),
    ])

    worst = max(max(nearest_distances(points, [points[plan.sites[0]]])), 1.0)
    pts = pd.DataFrame(points, columns=["lat", "lon"]).assign(
        name=[f"Patient {i + 1}" for i in range(n_pts)],
        detail=[f"{d:.1f} km to the nearest site" for d in dist],
        color=[ui.distance_rgb(d, worst) for d in dist])
    sites = pd.DataFrame(centers, columns=["lat", "lon"]).assign(
        name=[f"Site {n + 1}" for n in range(step2)], detail="opened by the planner",
        radius_m=radius * 1000)
    best_sites = pd.DataFrame([points[i] for i in opt_set], columns=["lat", "lon"]).assign(
        name="Best possible site", detail="from trying every set")
    nxt = pd.DataFrame([points[far]], columns=["lat", "lon"]).assign(
        name="Farthest patient", detail="the planner's next site")

    layers = [
        ui.rings(sites, "radius_m", ui.RGB_AMBER),
        pdk.Layer("ScatterplotLayer", data=pts, get_position="[lon, lat]", get_fill_color="color",
                  radius_min_pixels=6, get_radius=50, pickable=True),
        pdk.Layer("ScatterplotLayer", data=best_sites, get_position="[lon, lat]",
                  get_line_color=ui.RGB_HARBOR + [255], filled=False, stroked=True,
                  line_width_min_pixels=2, radius_min_pixels=13, get_radius=50, pickable=True),
        ui.dots(sites, ui.RGB_AMBER, 10, alpha=255),
    ]
    # The patient that sets the current worst trip, and so would be the next site.
    layers.append(pdk.Layer("ScatterplotLayer", data=nxt, get_position="[lon, lat]",
                            get_line_color=ui.RGB_BRICK + [255], filled=False, stroked=True,
                            line_width_min_pixels=3, radius_min_pixels=10, get_radius=50,
                            pickable=True))
    ui.legend([("Planner's sites", ui.AMBER), ("Best possible sites", ui.HARBOR),
               ("Farthest patient now", ui.BRICK)])
    ui.deck(layers, pts, tooltip="<b>{name}</b><br/>{detail}", height=460)
    st.caption("The rings have the current worst-trip radius, so every patient is inside at "
               "least one. The first site has no earlier sites to measure from, so it is simply "
               "the first patient in the list; after that every choice follows the rule.")

# ---------------------------------------------------------------------------
# Running time: measure both schedulers and fit the growth exponent.
# ---------------------------------------------------------------------------
with tab_time:
    st.markdown(
        "Both schedulers run on random waitlists with twice as many open slots as patients "
        "(m = 2n). Greedy builds the n × m cost matrix and scans one row per patient, so it "
        "grows like n·m, which is n² here. The Hungarian algorithm is O(n²(m + n)), so n³ in "
        "the worst case; on these inputs its augmenting paths are usually short, so it tends "
        "to grow more slowly than that bound.")
    largest = st.select_slider("Largest waitlist", [50, 100, 150, 200, 300], value=150)
    sizes = [s for s in (10, 25, 50, 75, 100, 150, 200, 300) if s <= largest]

    @st.cache_data(show_spinner="Timing both schedulers")
    def run(sizes_):
        return demo.time_schedulers(sizes_)

    if st.button("Run the benchmark", type="primary") or "bench" in st.session_state:
        rows = run(tuple(sizes))
        st.session_state["bench"] = True
        frame = pd.DataFrame([{"Patients": r.n, "Scheduler": name, "Milliseconds": ms}
                              for r in rows for name, ms in (("Greedy", r.greedy_ms),
                                                             ("Optimal", r.optimal_ms))])
        g_exp = demo.growth_exponent([r.n for r in rows], [r.greedy_ms for r in rows])
        o_exp = demo.growth_exponent([r.n for r in rows], [r.optimal_ms for r in rows])
        extra = [(r.greedy_cost - r.optimal_cost) / r.optimal_cost for r in rows
                 if r.optimal_cost]
        ui.figures([
            (f"n^{g_exp:.2f}", "greedy grows like", "harbor"),
            (f"n^{o_exp:.2f}", "optimal grows like", "amber"),
            (f"{sum(extra) / len(extra):.1%}" if extra else "n/a", "average extra cost of greedy"),
        ])
        left, right = st.columns(2, gap="large")
        with left:
            st.altair_chart(alt.Chart(frame).mark_line(point=True).encode(
                x=alt.X("Patients:Q", scale=alt.Scale(type="log", domain=[sizes[0], sizes[-1]],
                                                      nice=False)),
                y=alt.Y("Milliseconds:Q", scale=alt.Scale(type="log")),
                color=alt.Color("Scheduler:N", scale=alt.Scale(range=[ui.HARBOR, ui.AMBER])),
                tooltip=["Scheduler", "Patients", alt.Tooltip("Milliseconds:Q", format=".1f")],
            ).properties(height=300, title="Running time, log-log"), width="stretch")
        with right:
            st.dataframe(pd.DataFrame([{
                "Patients": r.n, "Greedy ms": round(r.greedy_ms, 1),
                "Optimal ms": round(r.optimal_ms, 1),
                "Greedy cost": round(r.greedy_cost), "Optimal cost": round(r.optimal_cost),
            } for r in rows]), hide_index=True, width="stretch")
        st.caption("Each time is the median of three runs on different random waitlists. On a "
                   "log-log plot, time proportional to n^a is a straight line of slope a, so "
                   "the exponents above are least-squares slopes. They depend on this computer "
                   "and on the inputs, so treat them as measurements, not proofs.")
