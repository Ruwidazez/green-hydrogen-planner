-- Approved Chapter 4, Tables 20–30. No additional application tables.
CREATE TABLE IF NOT EXISTS USER (
 user_id INTEGER PRIMARY KEY,
 username TEXT NOT NULL UNIQUE CHECK(length(trim(username)) BETWEEN 1 AND 100),
 password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('admin','planner','viewer')),
 failed_attempts INTEGER NOT NULL DEFAULT 0 CHECK(failed_attempts >= 0),
 locked_until TEXT,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS LOCATION (
 location_id INTEGER PRIMARY KEY,
 name TEXT NOT NULL,
 latitude REAL NOT NULL CHECK(latitude BETWEEN -90 AND 90),
 longitude REAL NOT NULL CHECK(longitude BETWEEN -180 AND 180)
);
CREATE TABLE IF NOT EXISTS WEATHER_DATA (
 record_id INTEGER PRIMARY KEY,
 location_id INTEGER NOT NULL REFERENCES LOCATION(location_id),
 record_time TEXT NOT NULL,
 solar_irradiance REAL NOT NULL CHECK(solar_irradiance BETWEEN 0 AND 1400),
 wind_speed REAL NOT NULL CHECK(wind_speed BETWEEN 0 AND 40),
 temperature REAL NOT NULL,
 humidity REAL NOT NULL CHECK(humidity BETWEEN 0 AND 100),
 solar_cf REAL NOT NULL CHECK(solar_cf BETWEEN 0 AND 1),
 wind_cf REAL NOT NULL CHECK(wind_cf BETWEEN 0 AND 1),
 UNIQUE(location_id, record_time)
);
CREATE TABLE IF NOT EXISTS MODEL_RUN (
 model_id INTEGER PRIMARY KEY,
 location_id INTEGER NOT NULL REFERENCES LOCATION(location_id),
 user_id INTEGER NOT NULL REFERENCES USER(user_id),
 target TEXT NOT NULL CHECK(target IN ('solar_cf','wind_cf')),
 algorithm TEXT NOT NULL CHECK(algorithm IN ('Random Forest','Linear Regression')),
 trained_at TEXT NOT NULL,
 mae REAL NOT NULL CHECK(mae >= 0),
 rmse REAL NOT NULL CHECK(rmse >= 0),
 r2_score REAL NOT NULL,
 is_active INTEGER NOT NULL DEFAULT 0 CHECK(is_active IN (0,1)),
 model_path TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_active_model ON MODEL_RUN(location_id,target) WHERE is_active = 1;
CREATE TABLE IF NOT EXISTS FORECAST_RUN (
 forecast_run_id INTEGER PRIMARY KEY,
 location_id INTEGER NOT NULL REFERENCES LOCATION(location_id),
 user_id INTEGER NOT NULL REFERENCES USER(user_id),
 solar_model_id INTEGER NOT NULL REFERENCES MODEL_RUN(model_id),
 wind_model_id INTEGER NOT NULL REFERENCES MODEL_RUN(model_id),
 start_time TEXT NOT NULL,
 horizon_days INTEGER NOT NULL CHECK(horizon_days BETWEEN 1 AND 7),
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS FORECAST (
 forecast_id INTEGER PRIMARY KEY,
 forecast_run_id INTEGER NOT NULL REFERENCES FORECAST_RUN(forecast_run_id),
 forecast_time TEXT NOT NULL,
 solar_cf REAL NOT NULL CHECK(solar_cf BETWEEN 0 AND 1),
 wind_cf REAL NOT NULL CHECK(wind_cf BETWEEN 0 AND 1),
 available_mw REAL NOT NULL CHECK(available_mw >= 0),
 h2_kg REAL NOT NULL CHECK(h2_kg >= 0)
);
CREATE TABLE IF NOT EXISTS SCENARIO (
 scenario_id INTEGER PRIMARY KEY,
 location_id INTEGER NOT NULL REFERENCES LOCATION(location_id),
 scenario_name TEXT NOT NULL CHECK(length(trim(scenario_name)) > 0),
 pv_capacity_mw REAL NOT NULL CHECK(pv_capacity_mw > 0),
 wind_capacity_mw REAL NOT NULL CHECK(wind_capacity_mw > 0),
 electrolyzer_mw REAL NOT NULL CHECK(electrolyzer_mw > 0),
 min_load_pct REAL NOT NULL CHECK(min_load_pct BETWEEN 0 AND 100),
 kwh_per_kg REAL NOT NULL CHECK(kwh_per_kg > 0),
 storage_capacity_kg REAL NOT NULL CHECK(storage_capacity_kg > 0),
 min_storage_kg REAL NOT NULL CHECK(min_storage_kg >= 0),
 initial_storage_kg REAL NOT NULL,
 daily_demand_kg REAL NOT NULL CHECK(daily_demand_kg >= 0),
 created_at TEXT NOT NULL,
 CHECK(min_storage_kg < initial_storage_kg AND initial_storage_kg <= storage_capacity_kg)
);
CREATE TABLE IF NOT EXISTS SIMULATION_RUN (
 run_id INTEGER PRIMARY KEY,
 scenario_id INTEGER NOT NULL REFERENCES SCENARIO(scenario_id),
 forecast_run_id INTEGER NOT NULL REFERENCES FORECAST_RUN(forecast_run_id),
 user_id INTEGER NOT NULL REFERENCES USER(user_id),
 run_at TEXT NOT NULL,
 total_h2_kg REAL NOT NULL CHECK(total_h2_kg >= 0),
 utilization_pct REAL NOT NULL CHECK(utilization_pct BETWEEN 0 AND 100),
 unmet_demand_kg REAL NOT NULL CHECK(unmet_demand_kg >= 0),
 curtailed_mwh REAL NOT NULL CHECK(curtailed_mwh >= 0),
 storage_full_pct REAL NOT NULL CHECK(storage_full_pct BETWEEN 0 AND 100)
);
CREATE TABLE IF NOT EXISTS SIMULATION_STEP (
 step_id INTEGER PRIMARY KEY,
 run_id INTEGER NOT NULL REFERENCES SIMULATION_RUN(run_id),
 step_time TEXT NOT NULL,
 available_mw REAL NOT NULL CHECK(available_mw >= 0),
 electrolyzer_mw REAL NOT NULL CHECK(electrolyzer_mw >= 0),
 h2_produced_kg REAL NOT NULL CHECK(h2_produced_kg >= 0),
 storage_level_kg REAL NOT NULL CHECK(storage_level_kg >= 0),
 demand_met_kg REAL NOT NULL CHECK(demand_met_kg >= 0),
 unmet_kg REAL NOT NULL CHECK(unmet_kg >= 0),
 curtailed_mwh REAL NOT NULL CHECK(curtailed_mwh >= 0)
);
CREATE TABLE IF NOT EXISTS RECOMMENDATION (
 recommendation_id INTEGER PRIMARY KEY,
 run_id INTEGER NOT NULL REFERENCES SIMULATION_RUN(run_id),
 category TEXT NOT NULL,
 message TEXT NOT NULL,
 priority TEXT NOT NULL CHECK(priority IN ('high','medium','low'))
);
CREATE TABLE IF NOT EXISTS SYSTEM_PARAMETER (
 param_key TEXT PRIMARY KEY NOT NULL,
 param_value REAL NOT NULL,
 description TEXT NOT NULL,
 updated_by INTEGER NOT NULL REFERENCES USER(user_id),
 updated_at TEXT NOT NULL,
 CHECK(param_key NOT IN ('elz_min_load_pct','storage_min_pct','storage_initial_pct','r1_curtailment_pct','r3_min_utilization_pct','r4_storage_full_pct') OR param_value BETWEEN 0 AND 100)
);
CREATE INDEX IF NOT EXISTS idx_weather_location_time ON WEATHER_DATA(location_id,record_time);
CREATE INDEX IF NOT EXISTS idx_model_user ON MODEL_RUN(user_id);
CREATE INDEX IF NOT EXISTS idx_model_location ON MODEL_RUN(location_id);
CREATE INDEX IF NOT EXISTS idx_forecast_run_location ON FORECAST_RUN(location_id);
CREATE INDEX IF NOT EXISTS idx_forecast_run_user ON FORECAST_RUN(user_id);
CREATE INDEX IF NOT EXISTS idx_forecast_solar_model ON FORECAST_RUN(solar_model_id);
CREATE INDEX IF NOT EXISTS idx_forecast_wind_model ON FORECAST_RUN(wind_model_id);
CREATE INDEX IF NOT EXISTS idx_forecast_run ON FORECAST(forecast_run_id);
CREATE INDEX IF NOT EXISTS idx_scenario_location ON SCENARIO(location_id);
CREATE INDEX IF NOT EXISTS idx_simulation_scenario ON SIMULATION_RUN(scenario_id);
CREATE INDEX IF NOT EXISTS idx_simulation_forecast ON SIMULATION_RUN(forecast_run_id);
CREATE INDEX IF NOT EXISTS idx_simulation_user ON SIMULATION_RUN(user_id);
CREATE INDEX IF NOT EXISTS idx_step_run ON SIMULATION_STEP(run_id);
CREATE INDEX IF NOT EXISTS idx_recommendation_run ON RECOMMENDATION(run_id);
CREATE INDEX IF NOT EXISTS idx_parameter_user ON SYSTEM_PARAMETER(updated_by);
