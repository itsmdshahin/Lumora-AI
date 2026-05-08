# Lumora App

Lumora is a full-stack dating demo with a FastAPI backend, MongoDB storage,
and a React frontend. The app includes auth, onboarding, discovery, matching,
chat, AI-assisted suggestions, profile polishing, safety checks, and a demo
premium upgrade.

## Setup

### Docker
```powershell
docker compose up
```

Open http://localhost:3000 and seed demo profiles with:

```powershell
docker compose exec backend python seed_data.py
```

Docker must be installed and running for this path. The compose file starts:

- React frontend: http://localhost:3000
- FastAPI backend: http://localhost:8000
- MongoDB: mongodb://localhost:27017

### Backend
MongoDB must be running before signup/login data can persist.

The backend reads database settings from `app/backend/.env`:

```env
MONGO_URL=mongodb://localhost:27017
DB_NAME=lumora
JWT_SECRET=change-this-before-production
```

Run locally:

```powershell
cd app/backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn server:app --reload
```

### Frontend
```powershell
cd app/frontend
npm install
npm start
```

### Seed Data
```powershell
cd app/backend
python seed_data.py
```

## Where Users And Passwords Are Stored

Signup writes users into MongoDB:

- Database: `lumora` unless `DB_NAME` is changed
- Collection: `users`
- Email field: `email`
- Password field: `password_hash`

Raw passwords are not stored. The backend hashes passwords with bcrypt before saving them.

To inspect users after MongoDB is running:

```powershell
mongosh
use lumora
db.users.find({}, { email: 1, name: 1, password_hash: 1, _id: 0 })
```
