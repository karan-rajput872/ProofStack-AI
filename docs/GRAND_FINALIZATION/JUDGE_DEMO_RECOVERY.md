# Judge Demo Recovery Guide

- If the local backend stops: `cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`
- If the local frontend stops: `cd frontend; npm run start`
- If Next.js `.next` cache hits Windows OneDrive `EINVAL readlink`: `cd frontend; cmd /c "if exist .next rmdir /s /q .next"; npm run build`
- If a guest session expires: click **Enter Demo** on `/` to provision a clean isolated workspace.
