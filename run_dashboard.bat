@echo off
cd frontend
if not exist node_modules (
    echo ==========================================
    echo Node Modules not found. Installing dependencies...
    echo This may take a few minutes.
    echo ==========================================
    cmd /c "npm install"
)

echo Starting Polymerket Live Dashboard...
echo Open http://localhost:3000 in your browser.
cmd /c "npm run dev"
pause
