"""
Real-time translation using LibreTranslate.
Handles concurrent async translation requests without blocking.
"""

import aiohttp
import asyncio
import time
from typing import Optional

class TranslationPipeline:
    """
    Manages real-time translation with concurrent request handling.
    Each translation request runs independently without blocking others.
    """
    
    def __init__(self, server_url: str = "http://127.0.0.1:5000"):
        self.server_url = server_url.rstrip('/')
        self.session: Optional[aiohttp.ClientSession] = None
        self.request_counter = 0
    
    async def initialize(self):
        """Start the HTTP session with connection pooling."""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=2.0)
            connector = aiohttp.TCPConnector(
                limit=20,
                ttl_dns_cache=300,
                keepalive_timeout=30
            )
            self.session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout
            )
            print(f"[Translation] ✅ Ready", flush=True)
    
    async def translate_chunk(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
        chunk_id: int,
        identity: str = "user"
    ) -> dict:
        """
        Translate a single text chunk asynchronously.
        Returns dict with translation result and metadata.
        """
        if self.session is None or self.session.closed:
            await self.initialize()
        
        # Skip if same language
        if source_lang == target_lang:
            return {
                "chunk_id": chunk_id,
                "original": text,
                "translated": text,
                "source": source_lang,
                "target": target_lang,
                "latency_ms": 0,
                "skipped": True
            }
        
        start_time = time.perf_counter()
        payload = {
            "q": text,
            "source": source_lang,
            "target": target_lang,
            "format": "text"
        }
        
        try:
            async with self.session.post(
                f"{self.server_url}/translate",
                json=payload
            ) as response:
                latency_ms = (time.perf_counter() - start_time) * 1000
                
                if response.status == 200:
                    data = await response.json()
                    translated = data.get("translatedText", text)
                    
                    return {
                        "chunk_id": chunk_id,
                        "original": text,
                        "translated": translated,
                        "source": source_lang,
                        "target": target_lang,
                        "latency_ms": latency_ms,
                        "success": True
                    }
                else:
                    return {
                        "chunk_id": chunk_id,
                        "original": text,
                        "translated": text,
                        "error": f"HTTP {response.status}",
                        "latency_ms": latency_ms,
                        "success": False
                    }
                    
        except asyncio.TimeoutError:
            latency_ms = (time.perf_counter() - start_time) * 1000
            return {
                "chunk_id": chunk_id,
                "original": text,
                "translated": text,
                "error": "timeout",
                "latency_ms": latency_ms,
                "success": False
            }
        except Exception as e:
            latency_ms = (time.perf_counter() - start_time) * 1000
            return {
                "chunk_id": chunk_id,
                "original": text,
                "translated": text,
                "error": str(e),
                "latency_ms": latency_ms,
                "success": False
            }
    
    def get_next_chunk_id(self) -> int:
        """Get next unique chunk ID."""
        self.request_counter += 1
        return self.request_counter
    
    async def close(self):
        """Close the HTTP session."""
        if self.session and not self.session.closed:
            await self.session.close()
