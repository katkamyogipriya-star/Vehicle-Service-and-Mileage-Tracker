# Vehicle Service & Mileage Tracker

A Streamlit + SQLite mini-project for tracking vehicles, fuel fills, mileage, service reminders, document expiry, and yearly running costs.

## Requirements
- Python 3.9 or newer
- Streamlit
- pandas
- A web browser

Install packages:
```bash
python -m pip install -r requirements.txt
```

## Run the project
Open Command Prompt / Terminal in this folder and run:
```bash
streamlit run app.py
```
Streamlit will show a local URL, usually `http://localhost:8501`.

## Features
1. Add bikes, cars, scooters, and other vehicles.
2. Record fuel date, litres, total cost, and odometer.
3. Calculate mileage (km/L) between consecutive fuel entries and display a trend chart.
4. Save service history and set next-service reminders by odometer and/or date.
5. Calculate estimated all-time cost per kilometre and create a yearly fuel/service cost report.
6. Track insurance, PUC, registration, and other document expiry dates.
7. Warn when the latest calculated mileage is at least 20% lower than the previous calculated fill mileage.

## Notes
- Data is stored in `vehicle_tracker.db` in the same folder as `app.py`.
- Mileage is calculated as the distance between consecutive odometer readings divided by the litres entered for the later fill. This is most accurate when each entry represents a full-tank-to-full-tank measurement.
- Service reminders appear on the dashboard when the target date is within 30 days or the target odometer is within 1,000 km.
- This starter project does not send phone/email notifications; reminders appear inside the app.

<!-- py -m streamlit run app.py -->