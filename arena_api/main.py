"""DadBench retired live generation on 2026-12-12. Saved rounds use the static site."""

from fastapi import FastAPI, HTTPException

app = FastAPI()


@app.get("/health")
async def health():
    return {"ok": True, "generation": "retired"}


@app.post("/round")
async def retired_round():
    raise HTTPException(status_code=410, detail="Live generation has ended. Reload DadBench to rank saved rounds.")
