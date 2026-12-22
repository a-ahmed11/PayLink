# PayLink Frontend

React + TypeScript + Vite + Tailwind CSS v4 dashboard for the PayLink FastAPI backend.
Axios for requests, React Router for navigation, Recharts for charts, Lucide for icons.

## Run

```bash
# 1. backend (from the PayLink folder)
uvicorn app.main:app --reload            # http://127.0.0.1:8000

# 2. frontend
cd frontend
cp .env.example .env                     # VITE_API_BASE_URL=http://127.0.0.1:8000
npm install
npm run dev                              # http://localhost:5173
```

`npm run build` type-checks and produces `dist/`.

## Pages and the endpoints they use

| Page | Endpoints |
|---|---|
| Overview | `GET /dashboard/summary`, `/dashboard/payments-over-time`, `/dashboard/recent-commissions`, `GET /payments/` |
| Payments | `GET /payments/` (filters: status, payment_id, date_from, date_to, paging), `GET /payments/{id}` |
| Wallets | `GET /dashboard/users`, `GET /wallets/{user_id}`, `POST /wallets/{user_id}/topups` |
| Billers | `GET /billers` |
| Reconciliation | `GET /dashboard/reconciliation-reports`, `GET /reconciliation/reports/{id}` |

All money figures are computed by the backend; the UI only formats them.

## Structure

```
src/lib/        api client, response types, formatters
src/hooks/      useApi (loading / error / reload)
src/components/ Layout (sidebar + top bar), shared UI (cards, badges, states, drawer)
src/pages/      one file per route
```
