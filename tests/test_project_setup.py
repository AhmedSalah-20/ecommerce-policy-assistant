
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_required_project_directories_exist():
    required_directories = [
        "configs",
        "data",
        "data_prep",
        "evaluation",
        "finetuning",
        "frontend",
        "src",
        "tests",
    ]

    for directory in required_directories:
        assert (PROJECT_ROOT / directory).is_dir(), (
            f"Missing project directory: {directory}"
        )


def test_required_setup_files_exist():
    required_files = [
        "README.md",
        "requirements.txt",
        ".gitignore",
        ".env.example",
    ]

    for filename in required_files:
        assert (PROJECT_ROOT / filename).is_file(), (
            f"Missing project file: {filename}"
        )
