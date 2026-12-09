import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

DB_PATH = Path(__file__).with_name("vehicle_tracker.db")
st.set_page_config(page_title="Vehicle Service & Mileage Tracker", page_icon="🚗", layout="wide")


# --------------------------- DATABASE ---------------------------
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_connection() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS vehicles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            vehicle_type TEXT NOT NULL,
            registration TEXT,
            make_model TEXT,
            added_on TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS fuel_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vehicle_id INTEGER NOT NULL,
            fill_date TEXT NOT NULL,
            litres REAL NOT NULL,
            cost REAL NOT NULL,
            odometer REAL NOT NULL,
            FOREIGN KEY(vehicle_id) REFERENCES vehicles(id)
        );

        CREATE TABLE IF NOT EXISTS service_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vehicle_id INTEGER NOT NULL,
            service_date TEXT NOT NULL,
            odometer REAL NOT NULL,
            service_type TEXT NOT NULL,
            cost REAL NOT NULL DEFAULT 0,
            notes TEXT,
            reminder_km REAL,
            reminder_date TEXT,
            FOREIGN KEY(vehicle_id) REFERENCES vehicles(id)
        );

        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vehicle_id INTEGER NOT NULL,
            document_type TEXT NOT NULL,
            expiry_date TEXT NOT NULL,
            notes TEXT,
            FOREIGN KEY(vehicle_id) REFERENCES vehicles(id)
        );
        """)


def query_df(sql, params=()):
    with get_connection() as conn:
        return pd.read_sql_query(sql, conn, params=params)


def execute(sql, params=()):
    with get_connection() as conn:
        conn.execute(sql, params)
        conn.commit()


def vehicle_options():
    df = query_df("SELECT id, name, registration FROM vehicles ORDER BY name")
    return df


def vehicle_label(row):
    reg = f" ({row['registration']})" if row["registration"] else ""
    return f"{row['name']}{reg}"


def mileage_data(vehicle_id):
    df = query_df(
        "SELECT fill_date, litres, cost, odometer FROM fuel_logs "
        "WHERE vehicle_id=? ORDER BY odometer, fill_date, id",
        (vehicle_id,),
    )
    if df.empty:
        return df
    df["distance_km"] = df["odometer"].diff()
    df["mileage"] = df["distance_km"] / df["litres"]
    df.loc[df["distance_km"] <= 0, "mileage"] = None
    df.loc[df.index[0], "mileage"] = None
    return df


def current_odometer(vehicle_id):
    values = []
    fuel = query_df("SELECT MAX(odometer) AS odo FROM fuel_logs WHERE vehicle_id=?", (vehicle_id,))
    service = query_df("SELECT MAX(odometer) AS odo FROM service_logs WHERE vehicle_id=?", (vehicle_id,))
    for frame in (fuel, service):
        if not frame.empty and pd.notna(frame.iloc[0]["odo"]):
            values.append(float(frame.iloc[0]["odo"]))
    return max(values) if values else 0.0


init_db()
st.title("🚗 Vehicle Service & Mileage Tracker")
st.caption("Keep your bike or car healthy, efficient, and cheap to run. Your data is stored locally in SQLite.")

vehicles = vehicle_options()

# --------------------------- SIDEBAR ---------------------------
with st.sidebar:
    st.header("Vehicle")
    if not vehicles.empty:
        selected_id = st.selectbox(
            "Choose a vehicle",
            vehicles["id"].tolist(),
            format_func=lambda x: vehicle_label(vehicles[vehicles["id"] == x].iloc[0]),
        )
    else:
        selected_id = None
        st.info("Add your first vehicle using the Vehicles page.")
    st.divider()
    st.caption("Local database: vehicle_tracker.db")


pages = ["Dashboard", "Vehicles", "Fuel & Mileage", "Services & Reminders", "Documents", "Yearly Cost Report"]
page = st.sidebar.radio("Navigate", pages)


# --------------------------- DASHBOARD ---------------------------
if page == "Dashboard":
    st.subheader("Dashboard")
    if selected_id is None:
        st.warning("Add a vehicle to start tracking fuel, mileage, services, and documents.")
    else:
        v = vehicles[vehicles["id"] == selected_id].iloc[0]
        odo = current_odometer(selected_id)
        mileage = mileage_data(selected_id)
        avg_mileage = mileage["mileage"].dropna().mean() if not mileage.empty else None

        c1, c2, c3 = st.columns(3)
        c1.metric("Vehicle", v["name"])
        c2.metric("Latest odometer", f"{odo:,.0f} km" if odo else "Not recorded")
        c3.metric("Average mileage", f"{avg_mileage:.2f} km/L" if pd.notna(avg_mileage) else "Not enough data")

        st.markdown("#### Upcoming reminders")
        today = date.today()
        services = query_df(
            "SELECT * FROM service_logs WHERE vehicle_id=? AND (reminder_date IS NOT NULL OR reminder_km IS NOT NULL)",
            (selected_id,),
        )
        reminders = []
        for _, item in services.iterrows():
            if pd.notna(item["reminder_date"]) and item["reminder_date"]:
                due = date.fromisoformat(item["reminder_date"])
                if due <= today + timedelta(days=30):
                    reminders.append(f"{item['service_type']}: date reminder {due.isoformat()}")
            if pd.notna(item["reminder_km"]) and item["reminder_km"]:
                remaining = float(item["reminder_km"]) - odo
                if remaining <= 1000:
                    reminders.append(f"{item['service_type']}: {remaining:,.0f} km until reminder (target {item['reminder_km']:,.0f} km)")
        if reminders:
            for reminder in reminders:
                st.warning(reminder)
        else:
            st.success("No service reminders due in the next 30 days / 1,000 km.")

        docs = query_df("SELECT * FROM documents WHERE vehicle_id=? ORDER BY expiry_date", (selected_id,))
        expiring = []
        for _, doc in docs.iterrows():
            expiry = date.fromisoformat(doc["expiry_date"])
            days = (expiry - today).days
            if days <= 30:
                expiring.append((doc["document_type"], expiry, days))
        st.markdown("#### Document expiry alerts")
        if expiring:
            for doc_type, expiry, days in expiring:
                st.error(f"{doc_type} expires on {expiry} ({'expired' if days < 0 else f'{days} days left'})")
        else:
            st.success("No documents expiring in the next 30 days.")

        st.markdown("#### Mileage trend")
        valid = mileage.dropna(subset=["mileage"])
        if not valid.empty:
            chart = valid[["fill_date", "mileage"]].set_index("fill_date")
            st.line_chart(chart)
        else:
            st.info("Add at least two fuel entries with increasing odometer readings to calculate mileage.")


# --------------------------- VEHICLES ---------------------------
elif page == "Vehicles":
    st.subheader("Add a vehicle")
    with st.form("vehicle_form", clear_on_submit=True):
        name = st.text_input("Vehicle name", placeholder="My Honda Activa")
        vehicle_type = st.selectbox("Vehicle type", ["Bike", "Car", "Scooter", "Other"])
        registration = st.text_input("Registration number (optional)")
        make_model = st.text_input("Make / model (optional)")
        submitted = st.form_submit_button("Save vehicle")
        if submitted:
            if not name.strip():
                st.error("Please enter a vehicle name.")
            else:
                execute(
                    "INSERT INTO vehicles(name, vehicle_type, registration, make_model, added_on) VALUES(?,?,?,?,?)",
                    (name.strip(), vehicle_type, registration.strip(), make_model.strip(), date.today().isoformat()),
                )
                st.success("Vehicle added. Refresh the page or select it in the sidebar.")

    st.markdown("#### Saved vehicles")
    if vehicles.empty:
        st.info("No vehicles added yet.")
    else:
        st.dataframe(vehicles.drop(columns=["id"]), use_container_width=True, hide_index=True)


# --------------------------- FUEL & MILEAGE ---------------------------
elif page == "Fuel & Mileage":
    st.subheader("Fuel fills and mileage")
    if selected_id is None:
        st.warning("Add a vehicle first.")
    else:
        with st.form("fuel_form", clear_on_submit=True):
            fill_date = st.date_input("Fill date", value=date.today())
            litres = st.number_input("Fuel filled (litres)", min_value=0.01, step=0.5, format="%.2f")
            cost = st.number_input("Total fuel cost", min_value=0.0, step=50.0)
            odo = st.number_input("Odometer reading (km)", min_value=0.0, step=100.0)
            save = st.form_submit_button("Save fuel entry")
            if save:
                previous = query_df(
                    "SELECT MAX(odometer) AS odo FROM fuel_logs WHERE vehicle_id=?", (selected_id,)
                ).iloc[0]["odo"]
                if pd.notna(previous) and odo <= float(previous):
                    st.error(f"Odometer must be greater than the previous fuel reading ({previous:.0f} km).")
                else:
                    execute(
                        "INSERT INTO fuel_logs(vehicle_id, fill_date, litres, cost, odometer) VALUES(?,?,?,?,?)",
                        (selected_id, fill_date.isoformat(), litres, cost, odo),
                    )
                    st.success("Fuel entry saved.")

        data = mileage_data(selected_id)
        if not data.empty:
            st.markdown("#### Mileage for each fill")
            display = data.copy()
            display["mileage"] = display["mileage"].round(2)
            display["distance_km"] = display["distance_km"].round(1)
            st.dataframe(display[["fill_date", "litres", "cost", "odometer", "distance_km", "mileage"]], use_container_width=True, hide_index=True)

            valid = data.dropna(subset=["mileage"]).copy()
            if not valid.empty:
                st.markdown("#### Mileage trend chart")
                st.line_chart(valid.set_index("fill_date")[["mileage"]])
                avg = valid["mileage"].mean()
                latest = valid.iloc[-1]["mileage"]
                st.metric("Average mileage", f"{avg:.2f} km/L")
                st.metric("Latest calculated mileage", f"{latest:.2f} km/L")
                if len(valid) >= 2:
                    previous_mileage = valid.iloc[-2]["mileage"]
                    if previous_mileage > 0 and latest < previous_mileage * 0.80:
                        drop = (1 - latest / previous_mileage) * 100
                        st.error(f"Sudden mileage drop detected: {drop:.1f}% lower than the previous fill. Check tyre pressure, traffic, fuel quality, or vehicle condition.")
            else:
                st.info("Mileage will appear after you enter a second fuel fill with a higher odometer reading.")
        else:
            st.info("No fuel entries yet.")


# --------------------------- SERVICES ---------------------------
elif page == "Services & Reminders":
    st.subheader("Service history and reminders")
    if selected_id is None:
        st.warning("Add a vehicle first.")
    else:
        with st.form("service_form", clear_on_submit=True):
            service_date = st.date_input("Service date", value=date.today())
            service_type = st.selectbox("Service type", ["General service", "Oil change", "Tyre change", "Brake service", "Battery", "Repair", "Other"])
            service_odo = st.number_input("Odometer at service (km)", min_value=0.0, step=100.0)
            service_cost = st.number_input("Service cost", min_value=0.0, step=100.0)
            notes = st.text_area("Notes (optional)")
            st.markdown("**Next service reminder (optional)**")
            reminder_km = st.number_input("Remind at odometer (km; enter 0 to skip)", min_value=0.0, step=500.0)
            reminder_date = st.date_input("Remind on date (optional)", value=date.today() + timedelta(days=180))
            use_date = st.checkbox("Set date reminder")
            save_service = st.form_submit_button("Save service")
            if save_service:
                execute(
                    "INSERT INTO service_logs(vehicle_id, service_date, odometer, service_type, cost, notes, reminder_km, reminder_date) VALUES(?,?,?,?,?,?,?,?)",
                    (selected_id, service_date.isoformat(), service_odo, service_type, service_cost, notes.strip(),
                     reminder_km if reminder_km > 0 else None,
                     reminder_date.isoformat() if use_date else None),
                )
                st.success("Service record saved.")

        history = query_df("SELECT service_date, service_type, odometer, cost, notes, reminder_km, reminder_date FROM service_logs WHERE vehicle_id=? ORDER BY service_date DESC", (selected_id,))
        st.markdown("#### Service history")
        if history.empty:
            st.info("No service records yet.")
        else:
            st.dataframe(history, use_container_width=True, hide_index=True)


# --------------------------- DOCUMENTS ---------------------------
elif page == "Documents":
    st.subheader("Insurance and pollution certificate expiry")
    if selected_id is None:
        st.warning("Add a vehicle first.")
    else:
        with st.form("document_form", clear_on_submit=True):
            doc_type = st.selectbox("Document", ["Insurance", "Pollution Under Control (PUC)", "Registration", "Other"])
            expiry = st.date_input("Expiry date", value=date.today() + timedelta(days=365))
            notes = st.text_input("Notes (optional)")
            save_doc = st.form_submit_button("Save document")
            if save_doc:
                execute(
                    "INSERT INTO documents(vehicle_id, document_type, expiry_date, notes) VALUES(?,?,?,?)",
                    (selected_id, doc_type, expiry.isoformat(), notes.strip()),
                )
                st.success("Document expiry saved.")

        docs = query_df("SELECT document_type, expiry_date, notes FROM documents WHERE vehicle_id=? ORDER BY expiry_date", (selected_id,))
        if docs.empty:
            st.info("No documents recorded.")
        else:
            today = date.today()
            docs["status"] = docs["expiry_date"].apply(
                lambda x: "Expired" if date.fromisoformat(x) < today else
                ("Expiring soon" if (date.fromisoformat(x) - today).days <= 30 else "Valid")
            )
            st.dataframe(docs, use_container_width=True, hide_index=True)


# --------------------------- YEARLY COST REPORT ---------------------------
elif page == "Yearly Cost Report":
    st.subheader("Yearly vehicle cost report")
    if selected_id is None:
        st.warning("Add a vehicle first.")
    else:
        current_year = date.today().year
        year = st.selectbox("Select year", list(range(current_year, current_year - 10, -1)))
        fuel = query_df("SELECT fill_date, cost FROM fuel_logs WHERE vehicle_id=?", (selected_id,))
        service = query_df("SELECT service_date, cost FROM service_logs WHERE vehicle_id=?", (selected_id,))
        fuel_year = fuel[fuel["fill_date"].str.startswith(str(year))] if not fuel.empty else fuel
        service_year = service[service["service_date"].str.startswith(str(year))] if not service.empty else service
        fuel_total = float(fuel_year["cost"].sum()) if not fuel_year.empty else 0.0
        service_total = float(service_year["cost"].sum()) if not service_year.empty else 0.0
        total = fuel_total + service_total

        a, b, c = st.columns(3)
        a.metric("Fuel cost", f"₹{fuel_total:,.2f}")
        b.metric("Service & repair cost", f"₹{service_total:,.2f}")
        c.metric("Total recorded cost", f"₹{total:,.2f}")

        odo = current_odometer(selected_id)
        first_odo = query_df("SELECT MIN(odometer) AS odo FROM fuel_logs WHERE vehicle_id=?", (selected_id,)).iloc[0]["odo"]
        distance = max(0.0, odo - float(first_odo)) if pd.notna(first_odo) else 0.0
        all_cost = query_df(
            "SELECT (SELECT COALESCE(SUM(cost),0) FROM fuel_logs WHERE vehicle_id=?) + "
            "(SELECT COALESCE(SUM(cost),0) FROM service_logs WHERE vehicle_id=?) AS total",
            (selected_id, selected_id),
        ).iloc[0]["total"]
        st.metric("Estimated recorded cost per km (all-time)", f"₹{float(all_cost)/distance:.2f}/km" if distance > 0 else "Not enough odometer data")

        report = pd.DataFrame([
            {"Category": "Fuel", "Cost": fuel_total},
            {"Category": "Service & repairs", "Cost": service_total},
        ])
        st.bar_chart(report.set_index("Category"))
        st.caption("Cost per km uses all recorded fuel and service costs divided by the distance between the first and latest fuel odometer readings. It is an estimate.")
        if not fuel_year.empty or not service_year.empty:
            st.markdown("#### Entries included in this year")
            st.write("Fuel entries")
            st.dataframe(fuel_year, use_container_width=True, hide_index=True)
            st.write("Service entries")
            st.dataframe(service_year, use_container_width=True, hide_index=True)

st.sidebar.divider()
st.sidebar.caption("Tip: For accurate mileage, enter every fuel fill and record the odometer reading each time.")
