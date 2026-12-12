# echo-speak

An English listening and speaking practice app for learners at any level. The goal is
language that holds up in real use.

Every scenario follows the same loop: understand, speak, get feedback, retry, and save
the phrases worth revisiting.

## Layout

| Path | Contents |
| --- | --- |
| `backend/` | FastAPI service: adapters, domain rules, services, HTTP routes |
| `frontend/` | Vue 3 single-page app |

## Requirements

- Python 3.15+
- ffmpeg, for audio transcoding and pronunciation assessment
- Node 20+ and pnpm 10+, for the frontend

## Running

Development runs two processes in two terminals; they talk only over HTTP.

Backend, from `backend/`:

```bash
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

Frontend, from `frontend/`:

```bash
pnpm install
pnpm dev        # vite on :5173, proxies /api to :8000
```

For a production run, build the SPA once with `pnpm build`; uvicorn then serves
`frontend/dist` and the API from a single process.

## License

MIT. See [LICENSE](LICENSE).