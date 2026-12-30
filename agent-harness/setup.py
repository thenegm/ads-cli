from setuptools import setup, find_namespace_packages

setup(
    name="cli-anything-ads",
    version="1.0.0",
    description="Command line for Keysight ADS circuit simulation (wraps hpeesofsim)",
    packages=find_namespace_packages(include=["cli_anything.*"]),
    package_data={"cli_anything.ads": ["skills/*.md"]},
    install_requires=["click>=8.0.0", "prompt-toolkit>=3.0.0"],
    extras_require={"plot": ["matplotlib"], "test": ["pytest", "pytest-xdist"]},
    entry_points={"console_scripts": ["cli-anything-ads=cli_anything.ads.ads_cli:main"]},
    python_requires=">=3.10",
)
