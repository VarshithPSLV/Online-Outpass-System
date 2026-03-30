@echo off
echo Starting CampusPass...

echo Starting Backend API...
start cmd /k "cd backend && ..\.venv\Scripts\activate.bat && uvicorn main:app --reload"

echo Starting Frontend Server...
start cmd /k "python serve_frontend.py"

echo Done! Windows should have popped up.
