from fastapi import APIRouter

# plain requests only, no Server-Sent Events: the Cloudflare tunnel doesn't stream them
router = APIRouter(tags=["interview"])
