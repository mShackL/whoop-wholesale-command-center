"""Wholesale Command Center: which retail partners need attention this week?

Run:  streamlit run app.py
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import db
import ulta

AUTHOR = "Meschach Loblack"

st.set_page_config(page_title="Wholesale Command Center for WHOOP", page_icon="📦", layout="wide")

ACCENT, ORANGE, RED, GREEN, GRAY = "#00E599", "#e76624", "#dc3c3d", "#00B37C", "#6f6f6f"  # ACCENT is the green used for main data series
PAGE, CARD, BORDER = "#111111", "#1A1A1A", "#2A2A2A"
INK, MUTED, GRID = "#efefef", "#9c9c9c", "#2A2A2A"
STATUS_COLOR = {"Stockout risk": RED, "Overstocked": ORANGE, "Healthy": GRAY}



st.markdown(f"""
<style>
.stApp {{ background: {PAGE}; }}
[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"] {{ background: {CARD}; border-color: {BORDER}; border-radius: 8px; }}
div[data-testid="stMetric"] {{ background: {CARD}; border: 1px solid {BORDER}; border-left: 3px solid {ACCENT};
    border-radius: 8px; padding: 12px 16px; }}
div[data-testid="stAlert"] {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px; color: {INK}; }}
div[data-testid="stAlert"] [data-testid="stAlertContainer"] {{ background: {CARD}; color: {INK}; }}
div[data-testid="stAlert"] * {{ color: {INK}; }}
h1 .accent {{ color: {ACCENT}; }}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ helpers
@st.cache_resource
def get_connection():
    return db.connect()


@st.cache_data
def query(name, **params):
    return db.run(get_connection(), name, **params)


@st.cache_data
def ulta_curve(rate, reorder_weeks):
    return ulta.opening_curve(rate, reorder_weeks)


def money(x):
    sign, x = ("-" if x < 0 else ""), abs(x)
    if x >= 999_500:
        return f"{sign}${x / 1e6:.1f}M"
    return f"{sign}${x / 1e3:.0f}K" if x >= 1_000 else f"{sign}${x:.0f}"


def dollars(x):
    """Whole dollars with commas, minus sign in front: $5,222,664 or -$24,363."""
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def style(fig, height=340, legend=False):
    fig.update_layout(
        height=height, showlegend=legend, bargap=0.35, margin=dict(l=8, r=16, t=30, b=8),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(color=INK, size=13),
        legend=dict(orientation="h", y=1.12, x=0), hoverlabel=dict(bgcolor=BORDER, font_color=INK),
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED, automargin=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont_color=MUTED, automargin=True)
    return fig


def chart(fig, key):
    st.plotly_chart(fig, width="stretch", key=key, config={"displayModeBar": False})


def show_sql(*names):
    with st.expander("View the SQL"):
        for name in names:
            st.caption(f"sql/{name}.sql")
            st.code(db.sql_text(name), language="sql")


# ------------------------------------------------------------------- header
con = get_connection()
as_of = con.cursor().execute("SELECT MAX(week_ending) FROM stg_pos").fetchone()[0]
partner_dim = con.cursor().execute("SELECT partner, region FROM dim_partner").df()
all_products = con.cursor().execute("SELECT product FROM dim_product").df()["product"].tolist()

st.markdown('# Wholesale Command Center for <span class="accent">WHOOP</span>', unsafe_allow_html=True)
st.caption(f"Built{f' by {AUTHOR}' if AUTHOR else ''} for the Business Analyst II, Commercial Analytics (Wholesale) application")
st.markdown(f"Which retail partners need attention this week, and what should we do? **Week ending {as_of:%B %d, %Y}**")
st.info("**Simulated data.** Retailers, products and device prices are real; band prices, wholesale "
        "prices, most store counts, sales, inventory and promotions are invented. Independent portfolio project, not affiliated with WHOOP.", icon="🧪")

f1, f2, f3 = st.columns(3)
regions = f1.multiselect("Region", sorted(partner_dim.region.unique()), placeholder="All regions")
available = partner_dim[partner_dim.region.isin(regions)] if regions else partner_dim
chosen = f2.multiselect("Retailer", available.partner.tolist(), placeholder="All retailers")
picked_products = f3.multiselect("Product", all_products, placeholder="All products")
st.caption("Filters apply to This week and Inventory.")

filters = dict(partners=chosen or available.partner.tolist(), products=picked_products or all_products)

tabs = st.tabs(["This week", "Inventory", "Promotions", "Ulta launch", "Data quality"])

# ---------------------------------------------------------------- inventory
# Built first because the actions on "This week" use these settings.
with tabs[1]:
    st.subheader("Who will run out, and who has too much?")
    s1, s2, s3 = st.columns(3)
    lead_time = s1.slider("Weeks for a new order to arrive", 1, 8, 3)
    target_weeks = s2.slider("Weeks of stock to hold", 2, 12, 6)
    overstock_weeks = s3.slider("Overstocked above (weeks)", 10, 26, 14)

    inv = query("inventory_position", **filters, lead_time=lead_time, target_weeks=target_weeks,
                overstock_weeks=overstock_weeks)
    inv["item"] = inv.partner + " · " + inv["product"].str.replace("WHOOP ", "")

    fig = go.Figure()
    for status, color in STATUS_COLOR.items():
        d = inv[inv.status == status]
        if len(d):
            fig.add_bar(
                y=d.item, x=d.weeks_total, orientation="h", name=status, marker_color=color,
                text=d.weeks_total.map("{:.1f}".format), textposition="outside", cliponaxis=False,
                customdata=d[["units_on_hand", "units_on_order", "weekly_demand"]],
                hovertemplate="<b>%{y}</b><br>%{x:.1f} weeks of supply<br>On hand %{customdata[0]:,.0f}"
                              "<br>On order %{customdata[1]:,.0f}<br>Expected weekly demand %{customdata[2]:,.0f}<extra></extra>")
    fig.add_vline(x=lead_time, line_color=INK, line_dash="dot", annotation_text="New order arrives",
                  annotation_font_color=MUTED, annotation_position="top")
    fig.update_yaxes(categoryorder="array", categoryarray=inv.item.tolist()[::-1], showgrid=False)
    fig.update_xaxes(title="Weeks of supply, on hand + on order")
    with st.container(border=True):
        chart(style(fig, height=110 + 26 * len(inv), legend=True), "inv")

    st.markdown("**Suggested orders**")
    st.dataframe(
        inv[["partner", "product", "status", "units_on_hand", "units_on_order", "weekly_demand",
             "weeks_on_hand_simple", "weeks_on_hand", "suggested_order", "excess_units"]].round(
                 {"weekly_demand": 0, "suggested_order": 0, "excess_units": 0}),
        hide_index=True, width="stretch",
        column_config={
            "partner": "Retailer", "product": "Product", "status": "Status",
            "units_on_hand": st.column_config.NumberColumn("On hand", format="localized"),
            "units_on_order": st.column_config.NumberColumn("On order", format="localized"),
            "weekly_demand": st.column_config.NumberColumn("Expected weekly demand", format="localized"),
            "weeks_on_hand_simple": st.column_config.NumberColumn("Weeks on hand (December pace)", format="%.1f"),
            "weeks_on_hand": st.column_config.NumberColumn("Weeks on hand (January pace)", format="%.1f"),
            "suggested_order": st.column_config.NumberColumn("Suggested order", format="localized"),
            "excess_units": st.column_config.NumberColumn("Excess units", format="localized"),
        })
    st.caption("Why two paces? Dividing stock by December sales makes everything look short. Expected demand is scaled "
               "down by how sales actually moved over the same weeks last year.")
    show_sql("inventory_position")

growth = query("growth", **filters)
growth["gap_units"] = growth.units_l4w - growth.expected_units


# ---------------------------------------------------------------- this week
def build_actions(inv, growth):
    """Turn the inventory and growth tables into a ranked list of things to do."""
    rows = []
    for r in inv[inv.status == "Stockout risk"].itertuples():
        rows.append(("Stockout risk", r.partner, r.product, r.units_short * r.wholesale_price,
                     f"Rush {r.units_short:,.0f} units of {r.product} to {r.partner}",
                     f"{r.weeks_total:.1f} weeks of supply left, but a normal order takes {lead_time}. "
                     f"Order {r.suggested_order:,.0f} in total to get back to a healthy level.", "WHOOP revenue at risk"))
    for r in inv[inv.status == "Overstocked"].itertuples():
        rows.append(("Overstocked", r.partner, r.product, r.excess_units * r.wholesale_price,
                     f"Pause {r.product} orders at {r.partner}",
                     f"{r.weeks_total:.1f} weeks of supply, {r.excess_units:,.0f} units more than needed. "
                     "Agree a sell-down plan before they ask to return it.", "excess stock at wholesale"))
    for r in growth[growth.gap_units < -0.15 * growth.expected_units].itertuples():
        rows.append(("Losing ground", r.partner, r.product, -r.gap_units * r.wholesale_price,
                     f"Find out why {r.product} is slipping at {r.partner}",
                     f"Units {r.unit_growth:+.0%} vs last year while everything else grew {r.peer_growth:.0%}. "
                     "Check placement, price and competitor launches.", "below expected in 4 weeks"))
    cols = ["type", "partner", "product", "value", "action", "why", "value_label"]
    return pd.DataFrame(rows, columns=cols).sort_values("value", ascending=False, ignore_index=True)


with tabs[0]:
    actions = build_actions(inv, growth)
    # The biggest issue of each kind, most urgent kind first
    urgency = {"Stockout risk": 0, "Losing ground": 1, "Overstocked": 2}
    top = actions.drop_duplicates("type").sort_values("type", key=lambda t: t.map(urgency))
    st.subheader("Do these first" if len(top) else "Nothing urgent for this selection")
    if len(top):
        icons = {"Stockout risk": "🔴", "Overstocked": "🟠", "Losing ground": "📉"}
        for col, a in zip(st.columns(len(top)), top.itertuples()):
            with col.container(border=True, height="stretch"):
                st.caption(f"{icons[a.type]} {a.type}")
                st.markdown(f"**{a.action}**")
                st.markdown(f"{a.why}".replace("$", r"\$"))
                st.markdown(f"**{money(a.value)}** {a.value_label}".replace("$", r"\$"))
        if len(actions) > len(top):
            with st.expander(f"See all {len(actions)} flagged items"):
                st.dataframe(actions.round({"value": 0})[["type", "action", "why", "value"]].style.format({"value": dollars}),
                             hide_index=True, width="stretch",
                             column_config={"type": "Issue", "action": "Action", "why": "Why", "value": "Value"})
        st.caption("The biggest issue of each type, at wholesale prices. Revenue at risk and excess stock are different "
                   "kinds of dollars, so they aren't added together.")

    established = growth[growth.sales_ly.notna()]
    yoy = established.sales_l4w.sum() / established.sales_ly.sum() - 1 if len(established) else None
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Retail sales, last 4 weeks", money(growth.sales_l4w.sum()), border=True)
    k2.metric("Growth vs last year", f"{yoy:+.1%}" if yoy is not None else "New", border=True,
              help="Only retailers that were also selling a year ago, so new accounts don't inflate it.")
    k3.metric("Units sold, last 4 weeks", f"{growth.units_l4w.sum():,.0f}", border=True)
    k4.metric("Weeks of supply", f"{inv.total_position.sum() / inv.weekly_demand.sum():.1f}", border=True,
              help="On hand plus on order, divided by expected weekly demand.")

    st.subheader("How is each retailer doing?")
    score = query("scorecard", **filters)
    # Styler changes only how numbers are shown; the cells stay numeric, so columns still sort as numbers.
    # Streamlit always shows empty numeric cells as "None", so "New" and "Online only" can't be displayed here
    # without turning these columns into text, which would break sorting. The caption below explains the blanks.
    score_view = (score.assign(sales_l4w=score.sales_l4w.round(), sales_growth=score.sales_growth * 100,
                               sell_through_rate=score.sell_through_rate * 100)
                  .style.format({"sales_l4w": dollars, "sales_growth": "{:+.1f}%", "units_l4w": "{:,.0f}",
                                 "sell_through_rate": "{:.0f}%", "units_per_door_per_week": "{:.1f}",
                                 "on_hand": "{:,.0f}"}))
    st.dataframe(
        score_view, hide_index=True, width="stretch",
        column_config={
            "partner": "Retailer", "region": "Region",
            "sales_l4w": "Retail sales (4 wks)",
            "sales_growth": "Growth vs last year",
            "units_l4w": "Units sold",
            "sell_through_rate": st.column_config.Column("Sell-through rate",
                                 help="Units sold ÷ (units sold + units still on hand)"),
            "units_per_door_per_week": st.column_config.Column("Units per store per week",
                                 help="Includes the retailer's online sales, so it flatters retailers with few stores."),
            "on_hand": "On hand",
        })
    st.caption("No growth figure means the retailer launched within the past year. No units per store means it sells online only.")

    with st.expander("Growth by product"):
        st.caption("Percentage points above or below the rest of the business")
        heat = growth.assign(gap=(growth.unit_growth - growth.peer_growth) * 100).dropna(subset="gap")
        if len(heat):
            grid = heat.pivot(index="partner", columns="product", values="gap")
            grid = grid[[p for p in all_products if p in grid]]
            fig = go.Figure(go.Heatmap(
                z=grid.values, x=grid.columns, y=grid.index, zmid=0, zmin=-30, zmax=30, showscale=False, xgap=3, ygap=3,
                colorscale=[[0, "#c23a3b"], [0.5, "#383838"], [1, "#2370cd"]], texttemplate="%{z:+.0f}",
                textfont=dict(color="#ffffff"), hovertemplate="%{y} · %{x}<br>%{z:+.1f} points<extra></extra>"))
            fig.update_yaxes(autorange="reversed")
            chart(style(fig, height=520), "heat")
        else:
            st.write("No retailer in this selection has a full year of history yet.")


    trend = query("weekly_trend", **filters)
    weekly = trend.groupby("week_ending", as_index=False)[["units_sold", "units_shipped"]].sum()
    weekly["units_shipped_avg"] = weekly.units_shipped.rolling(4).mean()
    fig = go.Figure()
    fig.add_scatter(x=weekly.week_ending, y=weekly.units_sold, name="Bought by shoppers",
                    line=dict(color=ACCENT, width=2), hovertemplate="%{y:,.0f}")
    fig.add_scatter(x=weekly.week_ending, y=weekly.units_shipped_avg, name="Shipped to retailers (4-week average)",
                    line=dict(color=ORANGE, width=2), hovertemplate="%{y:,.0f}")
    fig.update_layout(hovermode="x unified")
    fig.update_yaxes(title="Units per week", rangemode="tozero")
    with st.container(border=True):
        st.markdown("**Are we shipping ahead of what shoppers buy?**")
        chart(style(fig, legend=True), "trend")
    show_sql("scorecard", "weekly_trend", "growth")

# --------------------------------------------------------------- promotions
with tabs[2]:
    st.subheader("Did promotions create new sales, or just move them earlier?")
    with st.expander("Change assumptions"):
        p1, p2, _ = st.columns(3)
        funding = p1.slider("Share of the discount WHOOP pays for", 0, 100, 50, format="%d%%") / 100
        margin = p2.slider("WHOOP margin on wholesale price", 20, 80, 60, format="%d%%") / 100
    results = query("promo_results", funding_share=funding, margin=margin)
    measured = results.dropna(subset="lift").copy()
    measured["label"] = measured.promo_name + "<br>" + measured.partner + " · " + measured["product"].str.replace("WHOOP ", "")

    def verdict(r):
        if abs(r.net_new_units) < 0.10 * r.baseline_units:
            return "Too close to call"
        if r.net_new_units < 0:
            return "Don't repeat"
        return "Repeat" if r.net_profit > 0 else "Rework the funding"

    measured["verdict"] = measured.apply(verdict, axis=1)
    with st.container(border=True):
        st.markdown("**Profit after paying for the discount**")
        fig = go.Figure(go.Bar(
            y=measured.label, x=measured.net_profit, orientation="h",
            marker_color=[GRAY if verdict == "Too close to call" else GREEN if v > 0 else RED
                          for v, verdict in zip(measured.net_profit, measured.verdict)],
            text=measured.net_profit.map(money), textposition="outside", cliponaxis=False,
            hovertemplate="%{y}<br>%{x:$,.0f}<extra></extra>"))
        lo, hi = min(0, measured.net_profit.min()), max(0, measured.net_profit.max())
        fig.update_xaxes(range=[lo - 0.18 * (hi - lo), hi + 0.18 * (hi - lo)], tickformat="$~s")
        fig.update_yaxes(autorange="reversed", showgrid=False)
        fig.add_vline(x=0, line_color=MUTED, line_width=1)
        chart(style(fig, height=380).update_layout(bargap=0.55), "promo_profit")

    promo_view = (measured.round({"net_new_units": 0, "promo_cost": 0, "net_profit": 0})
                  .assign(discount=measured.discount * 100, lift=measured.lift * 100)
                  [["verdict", "promo_name", "partner", "product", "discount", "lift", "net_new_units", "promo_cost", "net_profit"]]
                  .style.format({"discount": "{:.0f}%", "lift": "{:+.0f}%", "net_new_units": "{:,.0f}",
                                 "promo_cost": dollars, "net_profit": dollars}))
    st.dataframe(
        promo_view, hide_index=True, width="stretch",
        column_config={
            "verdict": "Verdict", "promo_name": "Promotion", "partner": "Retailer", "product": "Product",
            "discount": "Discount", "lift": "Lift during promo", "net_new_units": "Net new units",
            "promo_cost": "Cost to WHOOP", "net_profit": "Net profit"})
    skipped = results.lift.isna().sum()
    st.markdown(f"""
- **How it works:** each promoted product is compared with the same product at retailers that weren't running a promo.
- **What it can't tell you:** Black Friday. All {skipped} of those promos ran at once, so there was nobody left to compare with.
  Holding out one retailer or region next year would fix that.
- **What's missing:** membership renewals. A new member who renews is worth more than the first sale, so profit here is a low estimate.
""")
    show_sql("promo_results")

# -------------------------------------------------------------- ulta launch
with tabs[3]:
    st.subheader("How many units should each Ulta store open with?")
    st.markdown("WHOOP 5.0 and WHOOP MG arrive at select Ulta Beauty stores in **March 2027** "
                "([announcement](https://hlth.com/insights/news/whoop-and-ulta-beauty-announce-retail-partnership-to-expand-access-to-wearable-health-technology)). "
                "Store count and demand aren't public, so set your own assumptions.")
    u1, u2, u3 = st.columns(3)
    stores = u1.slider("Stores at launch", 100, 1400, 500, step=50,
                       help="For context, Oura launched in 1,000 Ulta stores in November 2026.")
    rate = u1.slider("Devices sold per store per week", 0.2, 4.0, 1.0, step=0.1)
    mg_share = u2.slider("Share of devices that are MG", 5, 60, 25, step=5, format="%d%%") / 100
    attach = u2.slider("Bands sold per device", 0.0, 1.5, 0.4, step=0.1)
    target = u3.slider("Demand we want to meet", 80, 99, 95, format="%d%%") / 100
    reorder = u3.slider("Weeks for a reorder to reach stores", 1, 6, 2)

    items = {"WHOOP 5.0": (rate * (1 - mg_share), 179, ACCENT), "WHOOP MG": (rate * mg_share, 269, ORANGE)}
    curves = {name: ulta_curve(round(r, 4), reorder) for name, (r, _, _) in items.items()}
    picks = {name: ulta.smallest_order(c, target) for name, c in curves.items()}

    if None in picks.values():
        st.warning("Even 20 units per store can't meet this target. Lower the target or shorten the reorder time.")
    else:
        bands = round(attach * sum(picks.values()))
        order_value = stores * (sum(picks[n] * items[n][1] for n in items) + bands * 27)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("WHOOP 5.0 per store", picks["WHOOP 5.0"], border=True)
        k2.metric("WHOOP MG per store", picks["WHOOP MG"], border=True)
        k3.metric("Bands per store", bands, border=True)
        k4.metric("Opening order, at wholesale", money(order_value), border=True)

        left, right = st.columns(2)
        with left.container(border=True):
            st.markdown("**More stock helps less and less**")
            fig = go.Figure()
            for name, (_, _, color) in items.items():
                d = pd.DataFrame(curves[name]).head(max(picks.values()) + 5)
                fig.add_scatter(x=d.opening_units, y=d.demand_met, name=name, mode="lines", line=dict(color=color, width=2),
                                hovertemplate="%{x} units: %{y:.0%} of demand met")
                hit = d[d.opening_units == picks[name]]
                fig.add_scatter(x=hit.opening_units, y=hit.demand_met, mode="markers", showlegend=False, hoverinfo="skip",
                                marker=dict(color=color, size=11, line=dict(color=CARD, width=2)))
            fig.add_hline(y=target, line_dash="dot", line_color=INK, annotation_text=f"Target {target:.0%}",
                          annotation_font_color=MUTED, annotation_position="bottom right")
            fig.update_xaxes(title="Opening units per store", dtick=1)
            fig.update_yaxes(title="Share of demand met", tickformat=".0%")
            chart(style(fig, height=340, legend=True), "ulta_curve")
        with right.container(border=True):
            st.markdown("**What if we're wrong about demand?**")
            st.caption("Same opening order, first 13 weeks, all stores, devices only")
            rows = []
            for label, factor in [("40% lower", 0.6), ("As expected", 1.0), ("50% higher", 1.5)]:
                sims = [ulta.simulate(r * factor, picks[n], reorder) for n, (r, _, _) in items.items()]
                sold = sum(s["sold_per_store"] for s in sims) * stores
                missed = sum(s["missed_per_store"] for s in sims) * stores
                left_over = sum(s["left_per_store"] for s in sims) * stores
                rows.append((label, round(sold), round(missed), sold / (sold + missed) * 100, round(left_over)))
            st.dataframe(pd.DataFrame(rows, columns=["Demand", "Units sold", "Sales missed", "Demand met", "Stock left"]),
                         hide_index=True, width="stretch",
                         column_config={"Units sold": st.column_config.NumberColumn(format="localized"),
                                        "Sales missed": st.column_config.NumberColumn(format="localized"),
                                        "Demand met": st.column_config.NumberColumn(format="%.0f%%"),
                                        "Stock left": st.column_config.NumberColumn(format="localized")})
            st.markdown("Stock left stays on shelves for week 14 onward. It only becomes a problem if stores stop selling through it.")

        st.markdown("**What to watch in the first 90 days**")
        st.dataframe(pd.DataFrame([
            ("Devices per store per week", f"{rate:.1f} after the opening month", f"Above {rate * 1.5:.1f} by week 3", "Raise reorder levels now, before stores run dry"),
            ("Devices per store per week", f"{rate:.1f} after the opening month", f"Below {rate * 0.6:.1f} by week 6", "Hold reorders; check displays and staff training before discounting"),
            ("Demand met", f"{target:.0%}", f"Below {max(target - 0.05, 0):.0%} two weeks in a row", "Move stock toward the fastest-selling stores"),
            ("Bands per device", f"{attach:.1f}", f"Below {attach / 2:.1f} by week 6", "Try bundles or move bands next to devices"),
            ("Best Buy and DICK'S sales near Ulta stores", "In line with other stores", "Falling faster than stores with no Ulta nearby", "Ulta is taking sales, not adding them; review before expanding"),
        ], columns=["Metric", "Plan", "Trigger", "Then"]), hide_index=True, width="stretch")
    with st.expander("How the model works"):
        st.markdown("It simulates 8,000 stores for 13 weeks. Stores differ in how fast they sell, launch month runs above normal, "
                    "and each store reorders weekly back to its opening level. WHOOP 5.0 is valued at the assumed Peak wholesale "
                    "price (\\$179), MG at Life (\\$269) and bands at \\$27.")
        st.code((db.ROOT / "ulta.py").read_text(), language="python")

# ------------------------------------------------------------- data quality
with tabs[4]:
    st.subheader("Can we trust these numbers?")
    checks = query("data_checks")
    open_items = (checks.status == "Needs follow-up").sum()
    c1, c2, _ = st.columns(3)
    c1.metric("Needs follow-up", int(open_items), border=True)
    c2.metric("Fixed automatically", int(len(checks) - open_items), border=True)
    next_step = {
        "Duplicate file": "None. Ask the retailer to check their export",
        "Unknown product code": "Confirm the new code with the retailer",
        "Missing sales": "Request the missing file",
        "Stock does not add up": "Ask the retailer for a recount",
        "Unplanned discount": "Raise with the account manager"}
    st.dataframe(checks.assign(next=checks.check_name.map(next_step)), hide_index=True, width="stretch",
                 column_config={"check_name": "Check", "partner": "Retailer", "status": "Status", "detail": "What we found",
                                "week_ending": st.column_config.DateColumn("Week ending", format="MMM D, YYYY"), "next": "Next step"})
    st.markdown("**Metric definitions**")
    st.dataframe(pd.DataFrame([
        ("Sell-through (units sold)", "Units shoppers bought from the retailer", "Real demand. The number to trust most"),
        ("Sell-in (units shipped)", "Units WHOOP shipped to the retailer", "Our revenue, but it can run ahead of demand"),
        ("Sell-through rate", "Units sold in 4 weeks ÷ (units sold + units on hand)", "Compare retailers of different sizes"),
        ("Expected weekly demand", "Last 4 weeks' average × last year's change over the next 6 weeks", "Stops December from inflating January orders"),
        ("Weeks of supply", "(On hand + on order) ÷ expected weekly demand", "Stockout and overstock flags"),
        ("Growth vs last year", "Last 4 weeks ÷ the same 4 weeks last year − 1", "Leaves out retailers that weren't selling a year ago"),
        ("Net new units", "Extra units during a promo + change in the 3 weeks after", "Whether a promo truly added sales"),
    ], columns=["Metric", "Definition", "Use it for"]), hide_index=True, width="stretch")
    show_sql("stg_pos", "data_checks")
