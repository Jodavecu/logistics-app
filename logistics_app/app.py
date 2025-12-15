import streamlit as st
import pandas as pd
import math
import numpy as np
import pydeck as pdk
import altair as alt

# --- 1. Assumptions & Calculation Logic ---

def calculate_operations(
    vehicle_type,
    n_parcels,
    capacity,
    speed_kmh,
    distance_per_tour_km,
    handling_time_per_stop_min,
    driver_hours_per_day,
    driver_hourly_cost,
    vehicle_km_cost,
    co2_factor_g_km,

    carbon_tax_per_tonne,
    max_range_km=999, # Default high to ignore if not specified
    manual_vehicles=None
):
    """
    Calculates operational and cost KPIs for a single vehicle type fleet.
    Returns a dictionary of results.
    """
    
    # Basic Time Components
    driving_time_min = (distance_per_tour_km / speed_kmh) * 60
    handling_time_tour_min = capacity * handling_time_per_stop_min
    time_per_tour_min = driving_time_min + handling_time_tour_min
    
    # Productivity
    working_minutes = driver_hours_per_day * 60
    tours_per_driver = math.floor(working_minutes / time_per_tour_min)
    
    if tours_per_driver < 1:
        return None

    # Fleet Sizing
    daily_capacity_per_vehicle = tours_per_driver * capacity
    if daily_capacity_per_vehicle > 0:
        vehicles_required = math.ceil(n_parcels / daily_capacity_per_vehicle)
    else:
        vehicles_required = float('inf')

    # Totals
    total_tours_needed = math.ceil(n_parcels / capacity)
    
    calculated_required = math.ceil(total_tours_needed / tours_per_driver) if tours_per_driver > 0 else float('inf')
    
    capacity_warning = False
    
    if manual_vehicles is not None:
        vehicles_required = manual_vehicles
        # Check Capacity
        max_daily_capacity = vehicles_required * daily_capacity_per_vehicle
        if max_daily_capacity < n_parcels:
            capacity_warning = True
    else:
        vehicles_required = calculated_required

    # Range Check
    range_warning = False
    daily_dist_per_vehicle = 0
    if vehicles_required > 0:
        # Average distance per vehicle needed to cover demand
        # (Total Tours * Dist/Tour) / Vehicles
        daily_dist_per_vehicle = (total_tours_needed * distance_per_tour_km) / vehicles_required
        
        if daily_dist_per_vehicle > max_range_km:
            range_warning = True
    
    total_daily_distance_km = total_tours_needed * distance_per_tour_km
    total_driving_time_min = total_tours_needed * driving_time_min
    total_handling_time_min = total_tours_needed * handling_time_tour_min
    total_time_min = total_driving_time_min + total_handling_time_min
    
    # Costs
    daily_driver_cost = vehicles_required * driver_hours_per_day * driver_hourly_cost
    daily_vehicle_cost = total_daily_distance_km * vehicle_km_cost
    
    # Emissions & Carbon Tax
    total_co2_kg = (total_daily_distance_km * co2_factor_g_km) / 1000
    daily_co2_cost = (total_co2_kg / 1000) * carbon_tax_per_tonne
    
    total_daily_cost = daily_driver_cost + daily_vehicle_cost + daily_co2_cost
    cost_per_parcel = total_daily_cost / n_parcels if n_parcels > 0 else 0
    
    emissions_per_parcel_g = (total_co2_kg * 1000) / n_parcels if n_parcels > 0 else 0

    return {
        "Vehicle Type": vehicle_type,
        "Vehicles Required": vehicles_required,

        "Capacity Warning": capacity_warning,
        "Range Warning": range_warning,
        "Daily Dist/Vehicle (km)": round(daily_dist_per_vehicle, 1),
        "Tours / Day (Total)": total_tours_needed,
        "Tours / Vehicle": tours_per_driver,
        "Total Distance (km)": round(total_daily_distance_km, 1),
        "Total Time (h)": round(total_time_min / 60, 1),
        "Total Cost (€)": round(total_daily_cost, 2),
        "Driver Cost (€)": round(daily_driver_cost, 2),
        "Vehicle Cost (€)": round(daily_vehicle_cost, 2),
        "CO2 Cost (€)": round(daily_co2_cost, 2),
        "Cost / Parcel (€)": round(cost_per_parcel, 2),
        "CO2 Total (kg)": round(total_co2_kg, 2),
        "CO2 / Parcel (g)": round(emissions_per_parcel_g, 1)
    }

# --- Helper: Generate Map Data ---
def solve_tsp_nearest_neighbor(points):
    """
    Simple Nearest Neighbor Heuristic for TSP.
    points: list of dicts with 'lat', 'lon'.
    Returns: ordered list of points.
    """
    if len(points) <= 1:
        return points
    
    # Start at the first point
    path = [points[0]]
    remaining = points[1:]
    current_node = points[0]
    
    while remaining:
        nearest = None
        min_dist = float('inf')
        
        for p in remaining:
            d = (current_node['lat'] - p['lat'])**2 + (current_node['lon'] - p['lon'])**2
            if d < min_dist:
                min_dist = d
                nearest = p
                
        path.append(nearest)
        remaining.remove(nearest)
        current_node = nearest
        
    return path

def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371  # Earth radius in km
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2) * math.sin(dlat/2) + \
        math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * \
        math.sin(dlon/2) * math.sin(dlon/2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return R * c

def calculate_path_length_km(path_list):
    total_km = 0.0
    for i in range(len(path_list) - 1):
        p1 = path_list[i]
        p2 = path_list[i+1]
        total_km += haversine_km(p1[1], p1[0], p2[1], p2[0]) # path is [lon, lat]
    return total_km

def generate_map_data(center_lat, center_lon, num_points=20, optimize=False):
    data = []
    for _ in range(num_points):
        data.append({
            'lat': np.random.normal(center_lat, 0.02),
            'lon': np.random.normal(center_lon, 0.02)
        })
        
    if optimize:
        data = solve_tsp_nearest_neighbor(data)
        
    return pd.DataFrame(data)

# --- 2. Streamlit UI ---

st.set_page_config(page_title="Urban Logistics Estimator", layout="wide", page_icon="📦")

st.title("📦 Inner-City Green Milk-Run Calculator")
st.markdown("""

Compare a traditional **Baseline Scenario** (Van-based) against a **Green Scenario** (Cargo Bikes + E-Vans) 
for inner-city logistics operations in Stuttgart.
""")

with st.expander("ℹ️ How this works (Concept & Logic)"):
    st.markdown("""
    **1. The Concept:**
    *   **Baseline**: Traditional delivery where diesel vans drive from an external depot (Start) directly to all customers in the city.
    *   **Green Milk-Run**: A two-tier system. Goods go from the External Depot (Red) to Inner-City Micro-Hubs (Green). From there, **E-Cargo Bikes** handle the dense city center deliveries (Blue Dots), while **E-Vans** handle larger/heavier items or outer districts.
    
    **2. The Map:**
    *   **Red Dot**: The External Consolidation Center (outside the city).
    *   **Green Dots**: The Micro-Hubs where parcels are transferred to bikes.
    *   **Blue Dots**: Simulated random delivery locations generated around the city center.
    *   **Arcs**: Represent the flow of goods into the city hubs.
    
    **3. The Math:**
    *   We calculate the number of vehicles needed based on *Parcels per Day*, *Vehicle Capacity*, and *Speed*.
    *   **Cost** includes Driver Wages + Vehicle Operating Costs (€/km).
    *   **Emissions** are derived from distance traveled × CO₂ factor per vehicle type.
    """)


# --- Sidebar Inputs ---

st.sidebar.header("1. General Parameters")
total_parcels = st.sidebar.number_input("Total Parcels per Day", value=200, step=10)
working_hours = st.sidebar.number_input("Driver Working Hours/Day", value=8.0, step=0.5)
driver_cost_hr = st.sidebar.number_input("Driver Hourly Cost (€)", value=25.0, step=1.0)
days_per_month = st.sidebar.number_input("Working Days / Month", value=21, step=1)
days_per_year = st.sidebar.number_input("Working Days / Year", value=250, step=10)
carbon_tax = st.sidebar.number_input("Carbon Tax (€/tonne CO₂)", value=50.0, step=10.0, help="Cost of carbon emissions used for financial calculation.")

st.sidebar.markdown("---")
st.sidebar.header("2. Baseline Scenario (Diesel Van)")
base_capacity = st.sidebar.number_input("Baseline: Capacity (parcels)", value=80, step=5)
base_dist = st.sidebar.number_input("Baseline: Dist. per Tour (km)", value=40.0, step=1.0)
base_speed = st.sidebar.number_input("Baseline: Speed (km/h)", value=25.0, step=1.0)
base_handle = st.sidebar.number_input("Baseline: Handling (min/parcel)", value=3.0, step=0.5)
base_cost_km = st.sidebar.number_input("Baseline: Cost €/km (fuel+maint)", value=1.0, step=0.1)
base_co2 = st.sidebar.number_input("Baseline: Emission Factor (gCO2/km)", value=200.0, step=10.0, help="Approx. for Diesel Van")
base_purchase_cost = st.sidebar.number_input("Baseline: Purchase Cost (€)", value=45000.0, step=1000.0)

base_manual_override = st.sidebar.checkbox("Override Fleet Size?", key="base_man")
if base_manual_override:
    base_manual_n = st.sidebar.number_input("Manual Vehicle Count", value=5, step=1, key="base_n")
else:
    base_manual_n = None

st.sidebar.markdown("---")
st.sidebar.header("3. Green Scenario (Milk Run)")
st.sidebar.caption("Split operations between Cargo Bikes and E-Vans")

bike_share = st.sidebar.slider("Percent of Parcels via Cargo Bike", 0, 100, 60)
van_share = 100 - bike_share
st.sidebar.write(f"**Split:** {bike_share}% Bikes | {van_share}% E-Vans")

st.sidebar.markdown("**E-Cargo Bike Specs**")
bike_cap = st.sidebar.number_input("Bike: Capacity (parcels)", value=40, step=5)
bike_speed = st.sidebar.number_input("Bike: Avg Speed (km/h)", value=15.0, step=1.0)
bike_range = st.sidebar.number_input("Bike: Max Range (km)", value=60, step=10, help="Max distance on single charge.")
bike_dist = st.sidebar.number_input("Bike: Dist. per Tour (km)", value=12.0, step=1.0)
bike_handle = st.sidebar.number_input("Bike: Handling/Stop (min)", value=0.8, step=0.1)
bike_cost_km = st.sidebar.number_input("Bike: Cost €/km", value=0.1, step=0.05)
bike_co2 = 0.0 # Zero emission tailpipe
bike_purchase_cost = st.sidebar.number_input("Bike: Purchase Cost (€)", value=5000.0, step=500.0)
bike_manual_override = st.sidebar.checkbox("Override Fleet Size?", key="bike_man")
if bike_manual_override:
    bike_manual_n = st.sidebar.number_input("Manual Vehicle Count", value=10, step=1, key="bike_n")
else:
    bike_manual_n = None

st.sidebar.markdown("**E-Van Specs**")
evan_cap = st.sidebar.number_input("E-Van: Capacity (parcels)", value=120, step=10)
evan_speed = st.sidebar.number_input("E-Van: Avg Speed (km/h)", value=25.0, step=1.0)
evan_range = st.sidebar.number_input("E-Van: Max Range (km)", value=120, step=20, help="Max distance on single charge.")
evan_dist = st.sidebar.number_input("E-Van: Dist. per Tour (km)", value=25.0, step=1.0)
evan_handle = st.sidebar.number_input("E-Van: Handling/Stop (min)", value=1.5, step=0.1)
evan_cost_km = st.sidebar.number_input("E-Van: Cost €/km", value=0.6, step=0.1)
evan_co2 = 0.0
evan_purchase_cost = st.sidebar.number_input("E-Van: Purchase Cost (€)", value=55000.0, step=1000.0)
evan_manual_override = st.sidebar.checkbox("Override Fleet Size?", key="evan_man")
if evan_manual_override:
    evan_manual_n = st.sidebar.number_input("Manual Vehicle Count", value=3, step=1, key="evan_n")
else:
    evan_manual_n = None
evan_co2 = 50.0

st.sidebar.markdown("---")
st.sidebar.info("📝 **Note**: Cost & Emission factors are estimated values based on standard logistics literature (2024/25) for comparative purposes.")

# --- 3. Calculations ---

baseline_res = calculate_operations(
    "Diesel Van (Baseline)", total_parcels, base_capacity, base_speed, base_dist, base_handle, 
    working_hours, driver_cost_hr, base_cost_km, base_co2, carbon_tax, 9999, base_manual_n
)

n_bike_parcels = math.ceil(total_parcels * (bike_share / 100))
bike_res = calculate_operations(
    "E-Cargo Bike", n_bike_parcels, bike_cap, bike_speed, bike_dist, bike_handle,
    working_hours, driver_cost_hr, bike_cost_km, bike_co2, carbon_tax, bike_range, bike_manual_n
)

n_van_parcels = total_parcels - n_bike_parcels
evan_res = calculate_operations(
    "E-Van (Milk Run)", n_van_parcels, evan_cap, evan_speed, evan_dist, evan_handle,
    working_hours, driver_cost_hr, evan_cost_km, evan_co2, carbon_tax, evan_range, evan_manual_n
)

# Combine Green Results
if bike_res and evan_res:
    green_total_cost = bike_res["Total Cost (€)"] + evan_res["Total Cost (€)"]
    green_cost_parcel = green_total_cost / total_parcels
    green_total_emissions = bike_res["CO2 Total (kg)"] + evan_res["CO2 Total (kg)"]
    green_emissions_parcel = (green_total_emissions * 1000) / total_parcels
    
    green_combined_summary = {
        "Scenario": "Green Milk Run",
        "Vehicles": f"{bike_res['Vehicles Required']} Bikes + {evan_res['Vehicles Required']} E-Vans",
        "Total Cost (€)": green_total_cost,
        "Cost / Parcel (€)": green_cost_parcel,
        "CO2 Total (kg)": green_total_emissions,
        "CO2 / Parcel (g)": green_emissions_parcel
    }
else:
    green_combined_summary = None

# --- 4. Network Visualization ---
st.markdown("---")
st.subheader("🗺️ Network Visualization (Stuttgart)")

# Map View Controls
col_controls_1, col_controls_2 = st.columns([1, 2])
with col_controls_1:
    map_view = st.radio("Select Network:", ["Baseline (External Depot)", "Green Milk-Run (Hubs)"], horizontal=True)

with col_controls_2:
    # Default active layers depends on view, but let's give full control
    default_layers = ["Deliveries", "Routes/Paths", "Hubs/Depot"]
    visible_layers = st.multiselect(
        "Visible Layers:", 
        ["Deliveries", "Heatmap (Density)", "Hub Coverage", "Routes/Paths", "Hubs/Depot"],
        default=default_layers
    )

col_map, col_legend = st.columns([3, 1])

with col_map:
    # Stuttgart Coordinates
    stuttgart_lat, stuttgart_lon = 48.7758, 9.1829
    
    # Generate Data
    depot_data = pd.DataFrame([{'lat': 48.8, 'lon': 9.22, 'name': 'Ext. Depot', 'color': [255, 0, 0]}])
    hub_data = pd.DataFrame([
        {'lat': 48.7758, 'lon': 9.1829, 'name': 'City Hub West', 'color': [0, 255, 0]},
        {'lat': 48.7800, 'lon': 9.1900, 'name': 'City Hub East', 'color': [0, 255, 0]}
    ])
    
    # Fixed seed for consistent map between redraws
    np.random.seed(42)
    
    # Check if we should optimize
    optimize_routes = st.checkbox("🔄 Enable Route Optimization (TSP)", value=True, help="Reorders points to minimize distance (Nearest Neighbor).")
    
    delivery_data = generate_map_data(stuttgart_lat, stuttgart_lon, num_points=20, optimize=optimize_routes)
    
    layers = []

    # Common Layer: Deliveries (Blue Dots)
    if "Deliveries" in visible_layers:
        layer_deliveries = pdk.Layer(
            "ScatterplotLayer",
            delivery_data,
            get_position=["lon", "lat"],
            get_color=[0, 100, 255, 160],
            get_radius=80,
            pickable=True,
            auto_highlight=True,
        )
        layers.append(layer_deliveries)

    # Common Layer: Heatmap (Density)
    if "Heatmap (Density)" in visible_layers:
        layer_heatmap = pdk.Layer(
            "HeatmapLayer",
            delivery_data,
            get_position=["lon", "lat"],
            opacity=0.8,
            threshold=0.05,
            aggregation="MEAN"
        )
        layers.append(layer_heatmap)

    if map_view.startswith("Baseline"):
        # RED: Depot
        if "Hubs/Depot" in visible_layers:
            layer_depot = pdk.Layer(
                "ScatterplotLayer",
                depot_data,
                get_position=["lon", "lat"],
                get_color=[255, 0, 0, 200],
                get_radius=400,
                pickable=True,
            )
            layers.append(layer_depot)
        
        # ARCS: Depot -> Deliveries
        if "Routes/Paths" in visible_layers:
            baseline_arcs = delivery_data.copy()
            baseline_arcs['start_lat'] = depot_data.iloc[0]['lat']
            baseline_arcs['start_lon'] = depot_data.iloc[0]['lon']
            
            layer_arcs_base = pdk.Layer(
                "ArcLayer",
                data=baseline_arcs,
                get_source_position=["start_lon", "start_lat"],
                get_target_position=["lon", "lat"],
                get_source_color=[255, 0, 0, 80],
                get_target_color=[0, 100, 255, 80],
                get_width=2,
            )
            layers.append(layer_arcs_base)
        
    else: # Green Milk Run
        # GREEN: Hubs
        if "Hubs/Depot" in visible_layers:
            layer_hubs = pdk.Layer(
                "ScatterplotLayer",
                hub_data,
                get_position=["lon", "lat"],
                get_color=[0, 255, 0, 200],
                get_radius=300,
                pickable=True,
            )
            layers.append(layer_hubs)

        # COVERAGE: Hub Coverage Zones (Transparent Circles)
        if "Hub Coverage" in visible_layers:
            layer_coverage = pdk.Layer(
                "ScatterplotLayer",
                hub_data,
                get_position=["lon", "lat"],
                get_color=[0, 255, 0, 30], # Very transparent green
                get_line_color=[0, 255, 0, 100],
                get_radius=1500, # 1.5km radius
                stroked=True,
                filled=True,
                line_width_min_pixels=1,
                pickable=False,
            )
            layers.append(layer_coverage)
        
        # PATHS: Milk Run Loops
        if "Routes/Paths" in visible_layers:
            # Re-generate path logic only if needed (kept simple here as data prep is fast)
            # ... (Path generation logic reused from existing code structure, just wrapping layer append)
            
            # Add Hub to start/end of path
            path_points = []
            # Loop 1: West Hub
            path_1 = [[hub_data.iloc[0]['lon'], hub_data.iloc[0]['lat']]]
            for _, row in delivery_data.iloc[:10].iterrows():
                 path_1.append([row['lon'], row['lat']])
            path_1.append([hub_data.iloc[0]['lon'], hub_data.iloc[0]['lat']]) 
            
            # Loop 2: East Hub
            path_2 = [[hub_data.iloc[1]['lon'], hub_data.iloc[1]['lat']]]
            for _, row in delivery_data.iloc[10:].iterrows():
                 path_2.append([row['lon'], row['lat']])
            path_2.append([hub_data.iloc[1]['lon'], hub_data.iloc[1]['lat']]) 

            routes_data = pd.DataFrame([
                {'path': path_1, 'name': 'Milk Run Route 1'},
                {'path': path_2, 'name': 'Milk Run Route 2'}
            ])

            layer_paths = pdk.Layer(
                "PathLayer",
                routes_data,
                get_path="path",
                get_color=[0, 255, 0, 200],
                width_scale=20,
                width_min_pixels=3,
                pickable=True,
            )
            layers.append(layer_paths)
            
            # Calculate Total Simulated Distance
            sim_dist_1 = calculate_path_length_km(path_1)
            sim_dist_2 = calculate_path_length_km(path_2)
            total_sim_dist = sim_dist_1 + sim_dist_2
            
            st.metric("📏 Simulated Route Distance (This Run)", f"{total_sim_dist:.1f} km", 
                      help="Total distance of the generated Milk Run loops on the map. You can use this to adjust your 'Dist per Tour' inputs.")

    # View State
    view_state = pdk.ViewState(latitude=stuttgart_lat, longitude=stuttgart_lon, zoom=12, pitch=40)
    
    r = pdk.Deck(
        layers=layers,
        initial_view_state=view_state,
        tooltip={"text": "{name}"},
        map_style="mapbox://styles/mapbox/light-v9"
    )
    
    st.pydeck_chart(r)

with col_legend:
    st.markdown("#### Map Legend")
    if map_view.startswith("Baseline"):
        st.markdown("🔴 **Ext. Depot**: Start point outside city.")
        st.markdown("🔵 **Delivery**: Direct trips from Depot.")
        st.info("Visualizes the 'Problem': Long distances from outside the city for every delivery.")
    else:
        st.markdown("🟢 **Micro-Hub**: Inner-city consolidation.")
        st.markdown("➖ **Green Path**: The 'Milk Run' loop connecting deliveries.")
        st.info("Visualizes the 'Solution': Short, efficient loops staying within the city.")

# --- 5. Results Summary ---

# Helper to display content for a specific timeframe
def display_scenario_results(multiplier, label_suffix):
    # Top-level KPIs
    col1, col2, col3, col4 = st.columns(4)
    
    base_cost = baseline_res["Cost / Parcel (€)"] 
    
    # Scaling Totals
    base_total_cost = baseline_res["Total Cost (€)"] * multiplier
    green_total_cost = green_combined_summary["Total Cost (€)"] * multiplier
    
    base_total_co2 = baseline_res["CO2 Total (kg)"] * multiplier
    green_total_co2 = green_combined_summary["CO2 Total (kg)"] * multiplier
    
    # Savings
    cost_saving_total = base_total_cost - green_total_cost
    delta_color = "normal" if cost_saving_total >= 0 else "inverse"
    
    col1.metric("Baseline Cost/Parcel", f"€{baseline_res['Cost / Parcel (€)']:.2f}")
    if baseline_res.get("Capacity Warning"):
            st.warning("⚠️ Baseline fleet size insufficient for demand!")
            
    col2.metric("Green Cost/Parcel", f"€{green_combined_summary['Cost / Parcel (€)']:.2f}", 
                delta=f"{cost_saving_total:.2f} €", delta_color=delta_color)
                
    # Warnings Summary
    if bike_res.get("Capacity Warning") or evan_res.get("Capacity Warning"):
            st.warning("⚠️ Green fleet size insufficient for demand!")
            
    if bike_res.get("Range Warning"):
        st.error(f"⚠️ Bike Range Exceeded! ({bike_res['Daily Dist/Vehicle (km)']} km > Max)")
        
    if evan_res.get("Range Warning"):
         st.error(f"⚠️ E-Van Range Exceeded! ({evan_res['Daily Dist/Vehicle (km)']} km > Max)")
        
    co2_saving_total = base_total_co2 - green_total_co2
    col3.metric(f"Baseline CO₂ ({label_suffix})", f"{base_total_co2:,.1f} kg")
    col4.metric(f"Green CO₂ ({label_suffix})", f"{green_total_co2:,.1f} kg", 
                delta=f"{co2_saving_total:,.1f} kg", delta_color=delta_color)

    # --- Charts & Comparisons ---
    st.divider()
    
    col_chart_1, col_chart_2 = st.columns(2)
    
    # 1. Cost Comparison Chart
    cost_data = pd.DataFrame({
        "Scenario": ["Baseline", "Green Milk Run"],
        "Total Cost (€)": [base_total_cost, green_total_cost]
    }).set_index("Scenario")
    
    with col_chart_1:
        st.subheader(f"Total Cost (€) - {label_suffix}")
        st.bar_chart(cost_data, color="#ff4b4b")

    # 2. Emissions Comparison Chart
    co2_data = pd.DataFrame({
        "Scenario": ["Baseline", "Green Milk Run"],
        "Total CO2 (kg)": [base_total_co2, green_total_co2]
    }).set_index("Scenario")
    
    with col_chart_2:
        st.subheader(f"Total Emissions (kg) - {label_suffix}")
        st.bar_chart(co2_data, color="#00C853")
    

st.header("📊 Results Summary")

if baseline_res is None or bike_res is None or evan_res is None:
    st.error("Error in calculation (possibly infinite loops or invalid inputs). Check parameters.")
else:
    
    # Create Tabs for Timeframes
    tab_daily, tab_monthly, tab_annual = st.tabs(["Daily", "Monthly", "Annual"])

    # Render Tabs
    with tab_daily:
        display_scenario_results(1, "Daily")
        
    with tab_monthly:
        display_scenario_results(days_per_month, "Monthly")
        
    with tab_annual:
        display_scenario_results(days_per_year, "Annual")



    st.divider()
    
    # 3. Cost Structure (Pie Charts) - Structure % doesn't change with time, so keep outside or standard
    st.subheader("💰 Cost Structure Breakdown (Daily Basis)")
    col_pie1, col_pie2 = st.columns(2)
    
    # Baseline Structure
    driver_base = baseline_res["Driver Cost (€)"]
    vehicle_base = baseline_res["Vehicle Cost (€)"]
    co2_base = baseline_res["CO2 Cost (€)"]
    pie_base = pd.DataFrame({
        "Component": ["Driver Wages", "Vehicle Costs", "Carbon Tax"],
        "Cost (€)": [driver_base, vehicle_base, co2_base]
    })
    
    with col_pie1:
        st.markdown("**Baseline (Diesel Van)**")
        st.bar_chart(pie_base.set_index("Component"), color="#ff4b4b")
        
    # Green Structure
    if green_combined_summary:
        # Recalculate Green Breakdown
        green_driver = bike_res["Driver Cost (€)"] + evan_res["Driver Cost (€)"]
        green_vehicle = bike_res["Vehicle Cost (€)"] + evan_res["Vehicle Cost (€)"]
        green_co2 = bike_res["CO2 Cost (€)"] + evan_res["CO2 Cost (€)"]
        
        pie_green = pd.DataFrame({
            "Component": ["Driver Wages", "Vehicle Costs", "Carbon Tax"],
            "Cost (€)": [green_driver, green_vehicle, green_co2]
        })
        
        with col_pie2:
            st.markdown("**Green Scenario (Mixed Fleet)**")
            st.bar_chart(pie_green.set_index("Component"), color="#00C853")

    st.caption("Notice how the Green Scenario shifts costs: typically saving on Vehicle Costs (fuel/depreciation) while retaining Driver Costs.")

    # --- 4. Investment Analysis (ROI & Break-even) ---
    st.divider()
    st.subheader("📈 Investment Analysis & Break-even")
    
    # 1. Total CAPEX (Initial Investment)
    capex_base = baseline_res["Vehicles Required"] * base_purchase_cost
    capex_green = (bike_res["Vehicles Required"] * bike_purchase_cost) + (evan_res["Vehicles Required"] * evan_purchase_cost)
    
    investment_gap = capex_green - capex_base  # Extra investment needed for Green
    
    # 2. Annual OPEX & Savings
    annual_opex_base = baseline_res["Total Cost (€)"] * days_per_year
    annual_opex_green = green_combined_summary["Total Cost (€)"] * days_per_year
    annual_savings = annual_opex_base - annual_opex_green
    
    # 3. Payback Period
    if annual_savings > 0:
        payback_years = investment_gap / annual_savings
        roi_text = f"**{payback_years:.1f} Years**"
        if payback_years < 0: # Investment was actually lower for Green!
             roi_text = "Immediate (Green is cheaper upfront)"
    else:
        roi_text = "Never (Green is more expensive to operate)"

    # Display Metrics
    i_col1, i_col2, i_col3 = st.columns(3)
    i_col1.metric("Initial Investment (Green Fleet)", f"€{capex_green:,.0f}", delta=f"Gap: €{investment_gap:,.0f}", delta_color="inverse")
    i_col2.metric("Annual Operational Savings", f"€{annual_savings:,.0f}")
    i_col3.metric("Payback Period", roi_text)
    
    # 4. Break-even Chart (Cumulative Cost over 5 Years)
    years = range(6) # 0 to 5
    chart_data = []
    
    for y in years:
        # Baseline Cumulative
        cum_base = capex_base + (y * annual_opex_base)
        chart_data.append({"Year": y, "Scenario": "Baseline", "Cumulative Cost (€)": cum_base})
        
        # Green Cumulative
        cum_green = capex_green + (y * annual_opex_green)
        chart_data.append({"Year": y, "Scenario": "Green Milk-Run", "Cumulative Cost (€)": cum_green})
        
    df_chart = pd.DataFrame(chart_data)
    
    be_chart = alt.Chart(df_chart).mark_line(point=True).encode(
        x=alt.X("Year:O", title="Time (Years)"),
        y=alt.Y("Cumulative Cost (€):Q", title="Cumulative Cost (CAPEX + OPEX)"),
        color=alt.Color("Scenario", scale=alt.Scale(domain=['Baseline', 'Green Milk-Run'], range=['#ff4b4b', '#00C853'])),
        tooltip=["Year", "Scenario", alt.Tooltip("Cumulative Cost (€)", format=",.0f")]
    ).properties(height=300)
    
    st.altair_chart(be_chart, use_container_width=True)
    st.caption("The **Break-even Point** is where the Green line crosses below the Red line. This represents the moment your total spend (initial + operations) becomes lower than the Baseline.")

    # --- Sensitivity Analysis ---
    st.divider()
    st.subheader("🎚️ Sensitivity Analysis (What-if?)")
    
    with st.expander("Explore Future Scenarios"):
        s_col1, s_col2 = st.columns(2)
        wage_factor = s_col1.slider("Driver Wage Increase (%)", 0, 50, 0, step=5)
        fuel_factor = s_col2.slider("Diesel Fuel Cost Increase (%)", 0, 100, 0, step=10)
        
        # Recalculate Baseline Cost
        new_driver_cost = driver_cost_hr * (1 + wage_factor/100)
        new_diesel_km = base_cost_km * (1 + fuel_factor/100) # Simplified: assuming whole km cost increases
        
        sens_base_cost = (baseline_res["Vehicles Required"] * working_hours * new_driver_cost) + \
                         (baseline_res["Total Distance (km)"] * new_diesel_km)
        
        sens_green_cost = (bike_res["Vehicles Required"] * working_hours * new_driver_cost) + \
                          (evan_res["Vehicles Required"] * working_hours * new_driver_cost) + \
                          (bike_res["Total Distance (km)"] * bike_cost_km) + \
                          (evan_res["Total Distance (km)"] * evan_cost_km) # Assuming electricity stable
        
        diff = sens_base_cost - sens_green_cost
        
        st.write(f"**New Baseline Cost:** €{sens_base_cost:.2f} | **New Green Cost:** €{sens_green_cost:.2f}")

        # Heatmap Logic
        st.markdown("#### Maximum Savings Heatmap")
        st.caption("How Daily Savings (€) change with varying Diesel Price and Driver Wages.")
        
        # Grid range
        wage_increases = [-10, 0, 10, 20, 30] # percents
        fuel_increases = [-10, 0, 20, 50, 80] # percents
        
        # Prepare Data for Altair (Long Format)
        heatmap_rows = []
        
        for wage_inc in wage_increases:
            for fuel_inc in fuel_increases:
                # Calculate Costs
                # New Drivers (global for both)
                n_driver_c = driver_cost_hr * (1 + wage_inc/100)
                
                # New Diesel (Base only)
                n_diesel_c = (base_cost_km) * (1 + fuel_inc/100) 
                
                # Base Total
                c_base = (baseline_res["Vehicles Required"] * working_hours * n_driver_c) + \
                         (baseline_res["Total Distance (km)"] * n_diesel_c) + \
                         (baseline_res["CO2 Cost (€)"]) 
                
                # Green Total
                c_green = (bike_res["Vehicles Required"] * working_hours * n_driver_c) + \
                          (evan_res["Vehicles Required"] * working_hours * n_driver_c) + \
                          (bike_res["Total Distance (km)"] * bike_cost_km) + \
                          (evan_res["Total Distance (km)"] * evan_cost_km) + \
                          (bike_res["CO2 Cost (€)"] + evan_res["CO2 Cost (€)"])
                          
                savings = c_base - c_green
                
                heatmap_rows.append({
                    "Wage Increase": f"{wage_inc:+}%",
                    "Fuel Increase": f"{fuel_inc:+}%",
                    "Savings": int(savings),
                    "wage_sort": wage_inc,
                    "fuel_sort": fuel_inc
                })
            
        df_heatmap = pd.DataFrame(heatmap_rows)
        
        # Altair Chart
        base = alt.Chart(df_heatmap).encode(
            x=alt.X('Fuel Increase:O', sort=alt.EncodingSortField(field="fuel_sort")),
            y=alt.Y('Wage Increase:O', sort=alt.EncodingSortField(field="wage_sort", order="descending"))
        )
        
        heatmap = base.mark_rect().encode(
            color=alt.Color('Savings:Q', scale=alt.Scale(scheme='redyellowgreen'), title="Daily Savings (€)"),
            tooltip=['Wage Increase', 'Fuel Increase', 'Savings']
        )
        
        text = base.mark_text(baseline='middle').encode(
            text='Savings:Q',
            color=alt.value('black')
        )
        
        st.altair_chart(heatmap + text, use_container_width=True)
        st.altair_chart(heatmap + text, use_container_width=True)
        
        # --- Prepare Data for Report (Global Scope) ---
        # We re-calculate daily totals here to pass to the report function, 
        # ensuring they are defined in this scope.
        base_total_cost = baseline_res["Total Cost (€)"]
        green_total_cost = green_combined_summary["Total Cost (€)"]
        cost_saving_total = base_total_cost - green_total_cost
        
        base_total_co2 = baseline_res["CO2 Total (kg)"]
        green_total_co2 = green_combined_summary["CO2 Total (kg)"]
        co2_saving_total = base_total_co2 - green_total_co2

        st.altair_chart(heatmap + text, use_container_width=True)
        
    # --- Detailed Operational Table (Daily Data) ---
    st.divider()
    st.subheader("Detailed Operational Table (Daily Data)")
    
    # Create DataFrame
    df_data = [baseline_res, bike_res, evan_res]
    df = pd.DataFrame(df_data)
    
    format_mapping = {
        "Total Cost (€)": "€{:.2f}",
        "Cost / Parcel (€)": "€{:.2f}",
        "Total Distance (km)": "{:.1f} km",
        "Total Time (h)": "{:.1f} h",
        "CO2 Total (kg)": "{:.2f} kg",
        "CO2 / Parcel (g)": "{:.1f} g"
    }
    
    st.dataframe(df.style.format(format_mapping), use_container_width=True)

    # --- CSV Download ---
    csv = df.to_csv(index=False).encode('utf-8')
    st.download_button(
        label="📥 Download Results as CSV",
        data=csv,
        file_name='logistics_green_milk_run.csv',
        mime='text/csv',
    )

    # --- Prepare Data for Report (Global Scope) ---
    base_total_cost = baseline_res["Total Cost (€)"]
    green_total_cost = green_combined_summary["Total Cost (€)"]
    cost_saving_total = base_total_cost - green_total_cost
    
    base_total_co2 = baseline_res["CO2 Total (kg)"]
    green_total_co2 = green_combined_summary["CO2 Total (kg)"]
    co2_saving_total = base_total_co2 - green_total_co2

    # --- Strategic Recommendation Engine ---
    st.divider()
    st.subheader("💡 Strategic Recommendation")
    
    winner = "Green Milk-Run (Hubs)" if cost_saving_total > 0 else "Baseline (Direct Delivery)"
    savings = abs(cost_saving_total)
    recommendation_text = ""
    
    if cost_saving_total > 0:
        st.success(f"### ✅ Recommendation: Switch to {winner}")
        rec_body = f"**Why?** The Hub strategy saves **€{savings:.2f} per day** compared to direct delivery. This is primarily driven by using lower-cost bike logistics for the last mile and reducing expensive van kilometers."
        st.markdown(rec_body)
        recommendation_text = f"Recommendation: Switch to {winner}. The Hub strategy saves €{savings:.2f} per day compared to direct delivery."
    else:
        st.info(f"### ℹ️ Recommendation: Stick with {winner}")
        rec_body = f"**Why?** Direct delivery is currently **€{savings:.2f} cheaper per day**. The costs of operating two hubs and the extra handling time currently outweigh the savings from using bikes. Consider increasing **Demand Density** or **Bike Share** to make the Hub model viable."
        st.markdown(rec_body)
        recommendation_text = f"Recommendation: Stick with {winner}. Direct delivery is currently €{savings:.2f} cheaper per day."
        
    # Mini Comparison Table
    rec_data = pd.DataFrame({
        "Strategy": ["Baseline (Direct)", "Green (Hubs)"],
        "Daily Cost": [f"€{base_total_cost:.2f}", f"€{green_total_cost:.2f}"],
        "Emissions": [f"{base_total_co2:.1f} kg", f"{green_total_co2:.1f} kg"],
        "Verdict": ["❌" if cost_saving_total > 0 else "✅", "✅" if cost_saving_total > 0 else "❌"]
    })
    st.table(rec_data)

    # --- HTML Report Generation ---
    st.caption("Print this scenario to share with stakeholders:")
    
    def generate_html_report(base_total_cost, green_total_cost, cost_saving_total, co2_saving_total, base_total_co2, green_total_co2, baseline_res, green_combined_summary, bike_res, evan_res, carbon_tax, driver_cost_hr, total_parcels, bike_share, recommendation_text):
        html_content = f"""
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 40px; color: #333; }}
                h1 {{ color: #2C3E50; border-bottom: 2px solid #2C3E50; padding-bottom: 10px; }}
                h2 {{ color: #16A085; margin-top: 30px; }}
                .rec-box {{ background-color: #e8f8f5; padding: 20px; border: 2px solid #16A085; margin-bottom: 20px; border-radius: 8px; }}
                .summary-box {{ background-color: #f9f9f9; padding: 20px; border-left: 5px solid #16A085; margin-bottom: 20px; }}
                table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
                th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
                th {{ background-color: #f2f2f2; color: #2C3E50; }}
                .savings {{ color: #27ae60; font-weight: bold; font-size: 1.2em; }}
                .footer {{ margin-top: 50px; font-size: 0.8em; color: #777; border-top: 1px solid #ddd; padding-top: 10px; }}
            </style>
        </head>
        <body>
            <h1>Urban Logistics Executive Summary</h1>
            <p><strong>Date:</strong> {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}</p>
            
            <div class="rec-box">
                <h3>💡 Strategic Verdict</h3>
                <p style="font-size: 1.1em; font-weight: bold;">{recommendation_text}</p>
            </div>

            <div class="summary-box">
                <h3>🚀 Financial Impact</h3>
                <p>Switching to the Green Milk-Run model saves <span class="savings">€{cost_saving_total:.2f}</span> per day compared to the Baseline.</p>
                <p>Daily CO₂ emissions are reduced by <strong>{co2_saving_total:.1f} kg</strong>.</p>
            </div>

            <h2>1. Financial Overview (Daily)</h2>
            <table>
                <tr>
                    <th>Metric</th>
                    <th>Baseline (Diesel Van)</th>
                    <th>Green Scenario (Mixed Fleet)</th>
                    <th>Difference</th>
                </tr>
                <tr>
                    <td>Total Cost</td>
                    <td>€{base_total_cost:.2f}</td>
                    <td>€{green_total_cost:.2f}</td>
                    <td style="color: {{'green' if cost_saving_total > 0 else 'red'}}">€{cost_saving_total:.2f}</td>
                </tr>
                <tr>
                    <td>Cost per Parcel</td>
                    <td>€{baseline_res['Cost / Parcel (€)']:.2f}</td>
                    <td>€{green_combined_summary['Cost / Parcel (€)']:.2f}</td>
                    <td>€{baseline_res['Cost / Parcel (€)'] - green_combined_summary['Cost / Parcel (€)']:.2f}</td>
                </tr>
                <tr>
                    <td>Carbon Tax Paid</td>
                    <td>€{baseline_res['CO2 Cost (€)']:.2f}</td>
                    <td>€{bike_res['CO2 Cost (€)'] + evan_res['CO2 Cost (€)']:.2f}</td>
                    <td>-</td>
                </tr>
            </table>

            <h2>2. Operational & Fleet Config</h2>
            <table>
                <tr>
                    <th>Parameter</th>
                    <th>Baseline</th>
                    <th>Green Scenario</th>
                </tr>
                <tr>
                    <td>Fleet Size</td>
                    <td>{baseline_res['Vehicles Required']} Vans</td>
                    <td>{bike_res['Vehicles Required']} Bikes + {evan_res['Vehicles Required']} E-Vans</td>
                </tr>
                <tr>
                    <td>Total Distance</td>
                    <td>{baseline_res['Total Distance (km)']:.1f} km</td>
                    <td>{bike_res['Total Distance (km)'] + evan_res['Total Distance (km)']:.1f} km</td>
                </tr>
                <tr>
                    <td>Emissions (kg CO₂)</td>
                    <td>{base_total_co2:.1f}</td>
                    <td>{green_total_co2:.1f}</td>
                </tr>
            </table>

            <h2>3. Key Assumptions</h2>
            <ul>
                <li><strong>Total Parcels:</strong> {total_parcels} / day</li>
                <li><strong>Carbon Tax:</strong> €{carbon_tax}/tonne</li>
                <li><strong>Driver Wage:</strong> €{driver_cost_hr}/hour</li>
                <li><strong>Bike Share:</strong> {bike_share}% of parcels</li>
            </ul>

            <div class="footer">
                Generated by Urban Logistics Estimator App
            </div>
        </body>
        </html>
        """
        return html_content

    report_html = generate_html_report(
        base_total_cost, green_total_cost, cost_saving_total, co2_saving_total, 
        base_total_co2, green_total_co2, baseline_res, green_combined_summary, 
        bike_res, evan_res, carbon_tax, driver_cost_hr, total_parcels, bike_share, recommendation_text
    )
    st.download_button(
        label="📄 Download Executive Report",
        data=report_html,
        file_name=f"Logistics_Report_{pd.Timestamp.now().strftime('%Y%m%d')}.html",
        mime="text/html"
    )
    
    st.info("""
    **Note on Logic:**
    *   **Vehicles Required** is calculated by strictly rounding up the necessary daily capacity.
    *   **CO₂ Factors** are illustrative estimates (Diesel vs Grid Mix/Amortization).
    *   **Handling Time** is a major driver of cost in the Green Scenario due to more stops/smaller drops.
    """)

    # --- 6. Investment Analysis (ROI) ---
    st.divider()
    st.header("💰 Investment Analysis & ROI")
    
    roi_col1, roi_col2, roi_col3 = st.columns(3)
    
    # CAPEX Calculation
    capex_base = baseline_res["Vehicles Required"] * base_purchase_cost
    capex_green = (bike_res["Vehicles Required"] * bike_purchase_cost) + (evan_res["Vehicles Required"] * evan_purchase_cost)
    capex_diff = capex_green - capex_base
    
    # Savings (Annual)
    annual_savings = (baseline_res["Total Cost (€)"] - green_combined_summary["Total Cost (€)"]) * days_per_year
    
    with roi_col1:
        st.subheader("Initial Investment (CAPEX)")
        st.metric("Baseline Fleet Cost", f"€{capex_base:,.0f}")
        st.metric("Green Fleet Cost", f"€{capex_green:,.0f}", delta=f"{capex_diff:,.0f} €", delta_color="inverse")
    
    with roi_col2:
        st.subheader("Operational Savings")
        st.metric("Annual Savings", f"€{annual_savings:,.0f}", help=f"Based on {days_per_year} working days/year")
        
    with roi_col3:
        st.subheader("Payback Period")
        if capex_diff > 0 and annual_savings > 0:
            years_to_break_even = capex_diff / annual_savings
            months_to_break_even = years_to_break_even * 12
            st.metric("ROI / Break-even", f"{years_to_break_even:.1f} Years", f"({months_to_break_even:.0f} Months)")
        elif capex_diff <= 0:
            st.success("Green solution is cheaper upfront! Immediate ROI.")
        else:
            st.error("No savings generated. ROI impossible.")

    # --- 7. Scenario Comparator ---
    st.divider()
    st.header("⚖️ Scenario Comparator")
    
    if 'scenarios' not in st.session_state:
        st.session_state['scenarios'] = []

    c_col1, c_col2 = st.columns([1, 3])
    
    with c_col1:
        st.caption("Adjust inputs in the sidebar and click Save to add to the table.")
        scenario_name = st.text_input("Scenario Name", value=f"Scenario {len(st.session_state['scenarios'])+1}")
        if st.button("💾 Save Current Scenario"):
            # Snapshot of current key metrics
            new_scenario = {
                "Name": scenario_name,
                "Bike Share (%)": f"{bike_share}%",
                "Total Vehicles": green_combined_summary["Vehicles"],
                "Daily OpEx (€)": round(green_combined_summary["Total Cost (€)"], 2),
                "Annual OpEx (€)": round(green_combined_summary["Total Cost (€)"] * days_per_year, 0),
                "CAPEX (€)": round(capex_green, 0),
                "Daily CO2 (kg)": round(green_combined_summary["CO2 Total (kg)"], 1),
                "ROI (Years)": round(capex_diff / annual_savings, 1) if (capex_diff > 0 and annual_savings > 0) else "N/A"
            }
            st.session_state['scenarios'].append(new_scenario)
            st.success(f"Saved {scenario_name}!")
            
        if st.button("🗑️ Clear Scenarios"):
            st.session_state['scenarios'] = []
            st.rerun()

    with c_col2:
        if len(st.session_state['scenarios']) > 0:
            st.subheader("Comparison Table")
            
            # Add Baseline as reference row 0?
            # Or just show saved Scenarios. Let's show saved scenarios.
            comp_df = pd.DataFrame(st.session_state['scenarios'])
            st.dataframe(comp_df, use_container_width=True)
            
            # Highlight best option?
            # Simple highlight: finding min cost
            best_opex_idx = comp_df["Daily OpEx (€)"].idxmin()
            best_roi_name = comp_df.loc[best_opex_idx, "Name"]
            st.caption(f"💡 Best Operational Cost: **{best_roi_name}**")
            
        else:
            st.info("No scenarios saved yet. Save a few to compare!")
