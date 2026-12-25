# GitHub + Streamlit deployment

## 1. Create the public GitHub repository

Create a new public repository named `zippto-night-owl-analytics`. The challenge requires the repository to be created after 21 Dec 2026, 00:00 IST. Do not reuse an older repository.

From this project folder, run:

```bash
git init -b main
git add .
git commit -m "Build Zippto Night Owl analytics project"
git remote add origin https://github.com/YOUR_USERNAME/zippto-night-owl-analytics.git
git push -u origin main
```

The `.gitignore` prevents the large local SQLite database and duplicate uncompressed exports from being pushed. The dashboard's required compressed data files are included in `output/`.

## 2. Deploy the live dashboard

1. Sign in to Streamlit Community Cloud with your GitHub account.
2. Choose **New app** and select the `zippto-night-owl-analytics` repository and `main` branch.
3. Set the main file path to `app.py`.
4. Deploy. Streamlit installs packages from `requirements.txt`.
5. Open the generated app URL in a private/incognito browser window to confirm it works without a login.

## 3. Rebuild the analysis locally

```bash
pip install -r requirements.txt
python src/analysis.py
```

This regenerates the full uncompressed outputs and `output/zippto.db`. The SQL queries in `sql/answers.sql` can then be run against the SQLite database. The app reads the regular CSVs if present, otherwise it reads the compressed `.csv.gz` files included in the repo.

## 4. Final submission checks

- GitHub repository visibility is **Public**.
- Dashboard URL loads without login.
- `report/project_report.pdf` and `report/cfo_memo.pdf` are committed and open.
- The report includes the 12 answers and their query strings.
- The repository is new and created after the challenge unlock time.
- You can explain the timezone conversion, duplicate handling, fixed-cost allocation and experiment statistics without relying on AI during the walkthrough.
