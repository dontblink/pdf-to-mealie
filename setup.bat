@echo off
REM Windows batch script: create and activate a virtual environment, then install dependencies.

REM Create a Python virtual environment in the .venv directory
python -m venv .venv

REM Activate the virtual environment
call .venv\Scripts\activate.bat

REM Upgrade pip and install required packages from requirements.txt
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
