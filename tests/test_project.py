import sys
import importlib.util


def test_python_version():
    assert sys.version_info >= (3, 12)


def test_project_dependencies():
    packages = [
        "ollama",
        "langgraph",
        "pydantic",
        "dotenv",
        "httpx",
        "rich",
        "pytest",
        "pytest_asyncio",
    ]

    for package in packages:
        assert importlib.util.find_spec(package) is not None, (
            f"{package} is not installed"
        )
