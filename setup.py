from setuptools import setup, find_packages

setup(
    name="orbliss",
    version="0.2",
    packages=find_packages(),
    install_requires=[
        "typer",
        "rich",
        "prompt-toolkit",
        "pyfiglet"
    ],
    entry_points={
        "console_scripts": [
            "orbliss=orbliss.main:main"
        ]
    }
)