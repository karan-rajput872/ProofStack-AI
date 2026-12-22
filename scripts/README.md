# Development & Verification Scripts

PowerShell helper scripts for Windows 10/11 local development.

## Planned / Available Usage
- Run backend in one PowerShell terminal (`backend/`):
  `.\.venv\Scripts\Activate.ps1; uvicorn app.main:app --reload --port 8000`
- Run frontend in a second PowerShell terminal (`frontend/`):
  `npm run dev`
