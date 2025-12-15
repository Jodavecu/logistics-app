
import math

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
    co2_factor_g_km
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
    vehicles_required = math.ceil(total_tours_needed / tours_per_driver)
    
    total_daily_distance_km = total_tours_needed * distance_per_tour_km
    total_driving_time_min = total_tours_needed * driving_time_min
    total_handling_time_min = total_tours_needed * handling_time_tour_min
    total_time_min = total_driving_time_min + total_handling_time_min
    
    # Costs
    total_driver_cost = vehicles_required * driver_hours_per_day * driver_hourly_cost
    total_km_cost = total_daily_distance_km * vehicle_km_cost
    total_daily_cost = total_driver_cost + total_km_cost
    
    cost_per_parcel = total_daily_cost / n_parcels if n_parcels > 0 else 0
    
    # Emissions
    total_emissions_kg = (total_daily_distance_km * co2_factor_g_km) / 1000
    emissions_per_parcel_g = (total_emissions_kg * 1000) / n_parcels if n_parcels > 0 else 0

    return {
        "Vehicle Type": vehicle_type,
        "Vehicles Required": vehicles_required,
        "Tours / Day (Total)": total_tours_needed,
        "Tours / Vehicle": tours_per_driver,
        "Total Distance (km)": round(total_daily_distance_km, 1),
        "Total Time (h)": round(total_time_min / 60, 1),
        "Total Cost (€)": round(total_daily_cost, 2),
        "Cost / Parcel (€)": round(cost_per_parcel, 2),
        "CO2 Total (kg)": round(total_emissions_kg, 2),
        "CO2 / Parcel (g)": round(emissions_per_parcel_g, 1)
    }

# Default values from app.py
total_parcels = 200
working_hours = 8.0
driver_cost_hr = 25.0

# Baseline
base_capacity = 80
base_dist = 40.0
base_speed = 25.0
base_handle = 3.0
base_cost_km = 1.0
base_co2 = 200.0

# Bike
bike_share = 60
bike_cap = 25
bike_dist = 6.0
bike_speed = 15.0
bike_handle = 2.0
bike_cost_km = 0.1
bike_co2 = 20.0

# E-Van
evan_cap = 60
evan_dist = 15.0
evan_speed = 20.0
evan_handle = 2.5
evan_cost_km = 0.6
evan_co2 = 50.0

# 1. Baseline Calc
baseline_res = calculate_operations(
    "Diesel Van (Baseline)", total_parcels, base_capacity, base_speed, base_dist, base_handle, 
    working_hours, driver_cost_hr, base_cost_km, base_co2
)

# 2. Green Calc
n_bike_parcels = math.ceil(total_parcels * (bike_share / 100))
bike_res = calculate_operations(
    "E-Cargo Bike", n_bike_parcels, bike_cap, bike_speed, bike_dist, bike_handle,
    working_hours, driver_cost_hr, bike_cost_km, bike_co2
)

n_van_parcels = total_parcels - n_bike_parcels
evan_res = calculate_operations(
    "E-Van (Milk Run)", n_van_parcels, evan_cap, evan_speed, evan_dist, evan_handle,
    working_hours, driver_cost_hr, evan_cost_km, evan_co2
)

green_total_cost = bike_res["Total Cost (€)"] + evan_res["Total Cost (€)"]
green_cost_parcel = green_total_cost / total_parcels
green_total_emissions = bike_res["CO2 Total (kg)"] + evan_res["CO2 Total (kg)"]
green_emissions_parcel = (green_total_emissions * 1000) / total_parcels

print("--- REPORT DATA ---")
print(f"BASELINE: Cost/Parcel={baseline_res['Cost / Parcel (€)']}, TotalCost={baseline_res['Total Cost (€)']}, CO2/Parcel={baseline_res['CO2 / Parcel (g)']}")
print(f"GREEN: Cost/Parcel={round(green_cost_parcel, 2)}, TotalCost={round(green_total_cost, 2)}, CO2/Parcel={round(green_emissions_parcel, 1)}")
print(f"BIKES: Vehicles={bike_res['Vehicles Required']}, Tours={bike_res['Tours / Day (Total)']}")
print(f"EVANS: Vehicles={evan_res['Vehicles Required']}, Tours={evan_res['Tours / Day (Total)']}")
