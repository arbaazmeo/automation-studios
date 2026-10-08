"""Start the app with:  python -m studio"""

import uvicorn

from studio.config import settings


def main() -> None:
    print(f"Automation Studios running at http://{settings.host}:{settings.port}")
    uvicorn.run("studio.api.main:app", host=settings.host, port=settings.port, reload=True)


if __name__ == "__main__":
    main()
