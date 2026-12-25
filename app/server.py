import uvicorn

from app.api.app import create_app

app = create_app()


def main() -> None:
    """本地开发启动入口。"""
    uvicorn.run("app.server:app", host="0.0.0.0", port=8000, reload=True)


if __name__ == "__main__":
    main()
