# Smart Dashboard

![CI Status](https://github.com/sohamkanhe/SMART-DASHBOARD/actions/workflows/ci.yml/badge.svg)
![CD Status](https://github.com/sohamkanhe/SMART-DASHBOARD/actions/workflows/cd.yml/badge.svg)

A shopkeeper dashboard with MySQL-backed products and transactions, inventory CRUD, customer-aware sales tracking, and a Gemini-powered Text-to-SQL assistant built with LangChain and LangGraph.

## What it does

- Stores products and transactions in MySQL
- Imports `server/data/Products.csv` into the inventory table
- Lets the shopkeeper add, edit, and delete products, categories, prices, and stock
- Lets the shopkeeper add optional customer phone and email details to transactions
- Filters transactions by customer and downloads the filtered CSV
- Uses Python for the machine learning models
- Includes forecast models with linear regression, polynomial regression, decision tree regressor, and random forest regressor
- Includes product classification with decision tree, logistic regression, and random forest
- Lets the shopkeeper ask questions in plain English, generating read-only MySQL queries dynamically using Gemini AI and returning structured database results
- Adds chart filters for daily, weekday, monthly, and yearly breakdowns

## Tech Stack

- Frontend: React, Vite, Recharts, React Router, Axios
- Backend: Flask, Pandas, NumPy, scikit-learn, MySQL Connector, LangChain, LangGraph, Gemini
- Database: MySQL 8

## Setup

### Backend

```bash
cd server
../.venv/bin/pip install -r requirements.txt
```

Set these environment variables for Gemini:

- `GEMINI_API_KEY`
- optional `GEMINI_MODEL`

Set these environment variables for Razorpay:

- `RAZORPAY_KEY_ID`
- `RAZORPAY_KEY_SECRET`

If you want the frontend to know the Razorpay public key too, set:

- `VITE_RAZORPAY_KEY_ID`

Set these environment variables for MySQL if needed:

- `MYSQL_HOST`
- `MYSQL_PORT`
- `MYSQL_DATABASE`
- `MYSQL_USER`
- `MYSQL_PASSWORD`

### Frontend

```bash
cd client
npm install
```

## Run locally

### Backend

```bash
cd server
../.venv/bin/python app.py
```

Locally the backend listens on `http://127.0.0.1:5001` by default so it does not collide with the environment's built-in port 5000 service. Set `PORT=5000` if you want to match Docker.

### Frontend

```bash
cd client
npm run dev
```

## Docker

```bash
docker compose up --build
```

## Pages

- Dashboard
- Transactions
- Inventory
- Forecast
- Classification
- Clustering
- Charts
- Store Brain Assistant

## API

- `GET /api/products`
- `GET /api/inventory/products`
- `POST /api/inventory/products`
- `PUT /api/inventory/products/<id>`
- `DELETE /api/inventory/products/<id>`
- `GET /api/transactions`
- `POST /api/transactions`
- `PUT /api/transactions/<id>`
- `DELETE /api/transactions/<id>`
- `GET /api/transactions/export`
- `GET /api/customers`
- `GET /api/chart_data`
- `GET /api/predict/forecast?model=best|linear|polynomial|decision_tree|random_forest`
- `GET /api/predict/product_classification`
- `GET /api/predict/product_clustering`
- `GET|POST /api/assistant/query`

## CI/CD Pipeline

This project includes GitHub Actions workflows for continuous integration and automated deployment:

- **CI Workflow (`.github/workflows/ci.yml`)**:
  - **Frontend**: Runs ESLint and Vite build for the React app.
  - **Backend**: Runs Ruff linter and Pytest suite against a live MySQL 8 service container.
  - **Docker**: Validates `docker-compose.yml` and builds client & server container images.
  - **Kubernetes**: Validates K8s manifests in `k8s/` using `kubeconform`.
- **CD Workflow (`.github/workflows/cd.yml`)**:
  - Automatically builds and pushes production Docker images to GitHub Container Registry (`ghcr.io/sohamkanhe/smart-dashboard-client` and `ghcr.io/sohamkanhe/smart-dashboard-server`) on merges to `main` or version tags (`v*.*.*`).

## Notes

- The assistant answers by generating SQL and querying MySQL.
- If you want Gemini answers, put `GEMINI_API_KEY` in `server/.env`, export it in your shell, or pass it through Docker Compose before starting the backend.
- Razorpay secrets should stay on the backend. Only the public `RAZORPAY_KEY_ID` / `VITE_RAZORPAY_KEY_ID` should be used in the frontend when you add payment UI.
- Inventory stock is editable manually in the Inventory page.

