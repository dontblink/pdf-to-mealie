#!/usr/bin/env bash
# Linux/macOS shell script: create and activate a virtual environment, then install dependencies.

# Exit immediately if a command exits with a non-zero status.
set -e

# Create a Python virtual environment in the .venv directory
python3 -m venv .venv

# Activate the virtual environment
source .venv/bin/activate

# Upgrade pip and install required packages from requirements.txt
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
