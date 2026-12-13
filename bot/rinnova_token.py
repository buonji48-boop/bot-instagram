"""Rinnova il token di Instagram (dura 60 giorni) e lo scrive in un file temporaneo.
Il workflow poi lo salva di nuovo nei Secrets di GitHub."""
import os
from pathlib import Path

from common import richiesta, segreto

r = richiesta("GET", "https://graph.instagram.com/refresh_access_token",
              params={"grant_type": "ig_refresh_token", "access_token": segreto("IG_ACCESS_TOKEN")})
nuovo = r["access_token"]
print(f"::add-mask::{nuovo}")
Path(os.environ.get("RUNNER_TEMP", "/tmp"), "nuovo_token").write_text(nuovo, encoding="utf-8")
print(f"Token rinnovato: valido per altri {int(r.get('expires_in', 0)) // 86400} giorni.")
