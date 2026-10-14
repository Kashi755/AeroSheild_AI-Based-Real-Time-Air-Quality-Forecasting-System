# AeroShield — Air Quality Monitoring and Forecasting

A Streamlit app for live OpenAQ pollutant readings and experimental next-hour
AQI estimates for Indian cities represented in its historical training data.
The current training dataset covers 26 cities from 2015 through July 2020; it
does not include Sultanpur or every city in India.

## Repository layout

```
.
├── app.py                       # Streamlit entrypoint
├── live_monitor.py              # OpenAQ live readings
├── ml_forecast_component.py     # India AQI forecast UI
├── train_model.py               # Dataset download and training
└── models/                      # Generated model and metrics
```

## Train the India AQI model

Run `python train_model.py`. If `city_hour.csv` is not present, the script
downloads it from the public Kaggle dataset, then saves the model and
evaluation metrics under `models/`. The CSV and generated artifacts are
excluded from Git; rerun training in a fresh checkout before using the
forecast tab.

The model predicts next-hour AQI for cities in the dataset. Its data ends in
2020, and its current test MAE is worse than the persistence baseline, so treat
its estimates as experimental rather than operational forecasts.

## 2. Push to GitHub

```bash
git init
git add .
git commit -m "Initial commit: AeroShield air quality forecasting app"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

## 3. Deploy on Streamlit Community Cloud

1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with
   GitHub.
2. Click **"New app"**.
3. Pick your repository, the `main` branch, and set the main file path to
   `app.py`.
4. Open **"Advanced settings"** before deploying and choose a Python version
   (3.11 is a safe, well-supported choice for this stack). This is the
   reliable way to pin the Python version on Community Cloud right now — a
   `runtime.txt` file is sometimes ignored by the platform.
5. Click **Deploy**. The first build can take a few minutes since it's
   installing TensorFlow.

Your app will be live at `https://<your-app-name>.streamlit.app`.

## 4. Updating the app later

Any push to the branch you deployed from redeploys automatically. To change
the Python version afterwards, you have to delete the app and redeploy it
(Streamlit Cloud doesn't let you change Python version in place).

## Running locally

```bash
pip install -r requirements.txt
python train_model.py
streamlit run app.py
```

## Notes

- Live OpenAQ readings and the AQI forecast are separate features. The
   forecast uses manually entered readings and is not connected to live data.
