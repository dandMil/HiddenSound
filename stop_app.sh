#!/bin/bash

# HiddenSound - Stop Application Script
# Stops both backend (FastAPI) and frontend (React/Vite) servers

set -e

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Get the script directory (project root)
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PID_FILE="$SCRIPT_DIR/.app_pids"

# Check if PID file exists
if [ ! -f "$PID_FILE" ]; then
    echo -e "${YELLOW}No PID file found. Application may not be running.${NC}"
    
    # Try to find and kill processes by port (fallback method)
    echo "Attempting to find processes on ports 8000 (backend) and 3000/5173 (frontend)..."
    
    BACKEND_PID=$(lsof -ti:8000 2>/dev/null || true)
    FRONTEND_PID=$(lsof -ti:3000 2>/dev/null || lsof -ti:5173 2>/dev/null || true)
    
    if [ -z "$BACKEND_PID" ] && [ -z "$FRONTEND_PID" ]; then
        echo -e "${GREEN}No running processes found.${NC}"
        exit 0
    fi
    
    if [ -n "$BACKEND_PID" ]; then
        echo "Found backend process on port 8000 (PID: $BACKEND_PID)"
        kill $BACKEND_PID 2>/dev/null || true
    fi
    
    if [ -n "$FRONTEND_PID" ]; then
        echo "Found frontend process on port 3000/5173 (PID: $FRONTEND_PID)"
        kill $FRONTEND_PID 2>/dev/null || true
    fi
    
    echo -e "${GREEN}Stopped processes found on ports.${NC}"
    exit 0
fi

echo -e "${GREEN}Stopping HiddenSound application...${NC}"
echo ""

# Read PIDs from file
PIDS=()
while read pid; do
    if [ -n "$pid" ]; then
        PIDS+=("$pid")
    fi
done < "$PID_FILE"

# Stop processes
STOPPED=0
FAILED=0

for pid in "${PIDS[@]}"; do
    if ps -p "$pid" > /dev/null 2>&1; then
        echo "Stopping process (PID: $pid)..."
        kill "$pid" 2>/dev/null || true
        
        # Wait a moment for graceful shutdown
        sleep 1
        
        # Force kill if still running
        if ps -p "$pid" > /dev/null 2>&1; then
            echo "  Force killing process (PID: $pid)..."
            kill -9 "$pid" 2>/dev/null || true
        fi
        
        STOPPED=$((STOPPED + 1))
        echo "  ✓ Stopped"
    else
        echo "Process (PID: $pid) not found, already stopped"
    fi
done

# Cleanup PID file
rm -f "$PID_FILE"

# Also try to kill any processes on the ports (catch any stragglers)
echo ""
echo "Cleaning up any remaining processes on ports 8000, 3000, and 5173..."

BACKEND_PID=$(lsof -ti:8000 2>/dev/null || true)
FRONTEND_PID_3000=$(lsof -ti:3000 2>/dev/null || true)
FRONTEND_PID_5173=$(lsof -ti:5173 2>/dev/null || true)

if [ -n "$BACKEND_PID" ]; then
    echo "  Killing process on port 8000 (PID: $BACKEND_PID)..."
    kill $BACKEND_PID 2>/dev/null || true
    STOPPED=$((STOPPED + 1))
fi

if [ -n "$FRONTEND_PID_3000" ]; then
    echo "  Killing process on port 3000 (PID: $FRONTEND_PID_3000)..."
    kill $FRONTEND_PID_3000 2>/dev/null || true
    STOPPED=$((STOPPED + 1))
fi

if [ -n "$FRONTEND_PID_5173" ]; then
    echo "  Killing process on port 5173 (PID: $FRONTEND_PID_5173)..."
    kill $FRONTEND_PID_5173 2>/dev/null || true
    STOPPED=$((STOPPED + 1))
fi

echo ""
echo -e "${GREEN}✓ Application stopped successfully!${NC}"
echo "Stopped $STOPPED process(es)"

