#!/bin/bash

# HiddenSound - Start Application Script
# Starts both backend (FastAPI) and frontend (React/Vite) servers

set -e

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Get the script directory (project root)
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# PID file to track running processes
PID_FILE="$SCRIPT_DIR/.app_pids"

# Function to cleanup on exit
cleanup() {
    if [ -f "$PID_FILE" ]; then
        rm -f "$PID_FILE"
    fi
}

# Trap to cleanup on script exit
trap cleanup EXIT

# Check if app is already running
if [ -f "$PID_FILE" ]; then
    echo -e "${YELLOW}Warning: PID file exists. Checking if processes are still running...${NC}"
    while read pid; do
        if ps -p "$pid" > /dev/null 2>&1; then
            echo -e "${RED}Error: Application appears to be already running (PID: $pid)${NC}"
            echo "Use ./stop_app.sh to stop it first, or remove .app_pids file manually"
            exit 1
        fi
    done < "$PID_FILE"
    rm -f "$PID_FILE"
fi

echo -e "${GREEN}Starting HiddenSound application...${NC}"
echo ""

# Start Backend
echo -e "${GREEN}[1/2] Starting backend server...${NC}"

# Check if Pipenv is available
if command -v pipenv &> /dev/null && [ -f "Pipfile" ]; then
    echo "  Using Pipenv to start backend..."
    cd "$SCRIPT_DIR"
    pipenv run uvicorn app:app --reload --host 0.0.0.0 --port 8000 > backend.log 2>&1 &
    BACKEND_PID=$!
elif [ -d "venv" ] && [ -f "venv/bin/activate" ]; then
    echo "  Using virtual environment to start backend..."
    cd "$SCRIPT_DIR"
    "$SCRIPT_DIR/venv/bin/uvicorn" app:app --reload --host 0.0.0.0 --port 8000 > backend.log 2>&1 &
    BACKEND_PID=$!
else
    echo -e "${RED}Error: Neither Pipenv nor venv found. Please set up the backend environment first.${NC}"
    exit 1
fi

echo "  Backend started (PID: $BACKEND_PID)"
echo "  Backend logs: $SCRIPT_DIR/backend.log"
echo ""

# Wait a moment for backend to start
sleep 2

# Start Frontend
echo -e "${GREEN}[2/2] Starting frontend server...${NC}"

if [ ! -d "frontend" ]; then
    echo -e "${RED}Error: frontend directory not found!${NC}"
    kill $BACKEND_PID 2>/dev/null || true
    exit 1
fi

cd "$SCRIPT_DIR/frontend"

# Check if node_modules exists
if [ ! -d "node_modules" ]; then
    echo -e "${YELLOW}  Warning: node_modules not found. Installing dependencies...${NC}"
    npm install
fi

echo "  Starting frontend dev server..."
npm run dev > ../frontend.log 2>&1 &
FRONTEND_PID=$!

cd "$SCRIPT_DIR"

echo "  Frontend started (PID: $FRONTEND_PID)"
echo "  Frontend logs: $SCRIPT_DIR/frontend.log"
echo ""

# Save PIDs to file
echo "$BACKEND_PID" > "$PID_FILE"
echo "$FRONTEND_PID" >> "$PID_FILE"

# Wait a moment for frontend to start
sleep 2

echo -e "${GREEN}✓ Application started successfully!${NC}"
echo ""
echo "Backend API:  http://localhost:8000"
echo "Frontend UI:  http://localhost:3000"
echo ""
echo "To stop the application, run: ./stop_app.sh"
echo ""
echo "Logs:"
echo "  - Backend:  tail -f backend.log"
echo "  - Frontend: tail -f frontend.log"

