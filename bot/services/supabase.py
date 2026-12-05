from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from supabase import AsyncClient, AsyncClientOptions, acreate_client

from config import Settings


@asynccontextmanager
async def connect(
    settings: Settings, transport: httpx.AsyncBaseTransport | None = None
) -> AsyncIterator[AsyncClient]:
    async with httpx.AsyncClient(timeout=10, trust_env=False, transport=transport) as http:
        client: AsyncClient = await acreate_client(
            settings.supabase_url,
            settings.supabase_key,
            options=AsyncClientOptions(
                auto_refresh_token=False,
                persist_session=False,
                httpx_client=http,
            ),
        )
        yield client
