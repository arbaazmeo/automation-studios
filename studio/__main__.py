"""Start the app with:  python -m studio"""

import threading

import uvicorn

from studio.config import settings
from studio.sound_library import warm_cache


def main() -> None:
    # make the built-in music and sound effects in the background (first start only)
    threading.Thread(target=warm_cache, args=(settings.cache_dir,), daemon=True).start()
    print(f"Automation Studios running at http://{settings.host}:{settings.port}")
    uvicorn.run("studio.api.main:app", host=settings.host, port=settings.port, reload=True)


if __name__ == "__main__":
    main()
