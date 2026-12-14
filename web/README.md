# Understudy demo page

One read-only page: try the trained student on an invoice, the latest report card, and the router's last replay.
It reads everything from the Python API (`uv run understudy serve --demo-only` from the repo root).

```bash
cp .env.example .env.local   # NEXT_PUBLIC_API_URL points at the API
npm install
npm run dev                  # http://localhost:3000
```

Every invoice on the page is synthetic.
