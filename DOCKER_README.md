# Docker Setup for Real Estate CRM Automation

This document explains how to run the Real Estate CRM Automation application using Docker.

## Project Structure

```
Real-estate_CRM Automation/
├── backend/                    # FastAPI Backend
│   ├── Dockerfile             # Production backend image
│   ├── Dockerfile.dev         # Development backend image
│   ├── requirements.txt       # Python dependencies
│   ├── .dockerignore
│   └── app/                   # Application code
├── frontend/crm_automation_FD/ # React + Vite Frontend
│   ├── Dockerfile             # Production frontend image (nginx)
│   ├── Dockerfile.dev         # Development frontend image
│   ├── nginx.conf             # Nginx configuration
│   ├── package.json           # Node dependencies
│   └── .dockerignore
├── docker-compose.yml         # Production orchestration
├── docker-compose.dev.yml     # Development orchestration
├── .env.example               # Environment variables template
├── .dockerignore              # Root docker ignore
└── DOCKER_README.md           # This file
```

## Prerequisites

- Docker Desktop (Windows/Mac) or Docker Engine (Linux)
- Docker Compose v2+

## Quick Start (Production)

### 1. Configure Environment Variables

```bash
# Copy the example file
cp .env.example .env

# Edit .env with your actual API keys and secrets
# Required variables:
# - GEMINI_API_KEY
# - GROQ_API_KEY
# - TWILIO_ACCOUNT_SID
# - TWILIO_AUTH_TOKEN
# - TWILIO_WHATSAPP_FROM
# - TWILIO_WHATSAPP_TO
# - FIREBASE_SERVICE_ACCOUNT_JSON (optional, for Render deployment)
```

### 2. Build and Run Production Containers

```bash
# Build and start all services
docker-compose up -d --build

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

### 3. Access the Application

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Documentation**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/api/health

## Development Setup

For development with hot reloading:

```bash
# Copy environment file
cp .env.example .env

# Start development environment
docker-compose -f docker-compose.dev.yml up -d --build

# View logs
docker-compose -f docker-compose.dev.yml logs -f

# Stop development environment
docker-compose -f docker-compose.dev.yml down
```

### Development Access

- **Frontend**: http://localhost:5173 (with HMR)
- **Backend API**: http://localhost:8000 (with auto-reload)
- **API Documentation**: http://localhost:8000/docs

## Docker Commands Reference

### Production Commands

```bash
# Build images
docker-compose build

# Build specific service
docker-compose build backend
docker-compose build frontend

# Start in background
docker-compose up -d

# Start with logs
docker-compose up

# View logs
docker-compose logs -f backend
docker-compose logs -f frontend

# Stop services
docker-compose down

# Stop and remove volumes
docker-compose down -v

# Restart services
docker-compose restart

# Scale services (if needed)
docker-compose up -d --scale backend=2
```

### Development Commands

```bash
# Build development images
docker-compose -f docker-compose.dev.yml build

# Start development environment
docker-compose -f docker-compose.dev.yml up -d

# View development logs
docker-compose -f docker-compose.dev.yml logs -f

# Execute commands in running containers
docker-compose -f docker-compose.dev.yml exec backend bash
docker-compose -f docker-compose.dev.yml exec frontend sh

# Run tests in backend
docker-compose -f docker-compose.dev.yml exec backend pytest

# Run tests in frontend
docker-compose -f docker-compose.dev.yml exec frontend npm test
```

## Environment Variables

### Backend (.env for docker-compose)

| Variable | Description | Required |
|----------|-------------|----------|
| `GEMINI_API_KEY` | Google Gemini API key | Yes |
| `GROQ_API_KEY` | Groq API key for LLM | Yes |
| `TWILIO_ACCOUNT_SID` | Twilio Account SID | Yes |
| `TWILIO_AUTH_TOKEN` | Twilio Auth Token | Yes |
| `TWILIO_WHATSAPP_FROM` | WhatsApp sender number | Yes |
| `TWILIO_WHATSAPP_TO` | WhatsApp recipient number | Yes |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | Firebase service account JSON (single line) | For production |
| `FIREBASE_PROJECT_ID` | Firebase project ID | Yes |
| `FRONTEND_URL` | Frontend URL for CORS | Yes |

### Frontend

The frontend uses Vite environment variables prefixed with `VITE_`:

| Variable | Description | Default |
|----------|-------------|---------|
| `VITE_API_BASE_URL` | Backend API base URL | `http://localhost:8000` |

## Production Deployment Notes

### Firebase Credentials

For production deployment (e.g., Render, Railway, AWS):

1. **Option 1**: Use `FIREBASE_SERVICE_ACCOUNT_JSON` environment variable
   - Convert your `firebase-service-account.json` to a single-line JSON string
   - Set as environment variable in your deployment platform

2. **Option 2**: Mount the file as a secret
   - Use Docker secrets or platform-specific secret management

### SSL/HTTPS

For production, configure a reverse proxy (nginx, Traefik, Cloudflare) in front of the containers to handle SSL termination.

### Database

The application uses Firebase Firestore - no separate database container needed.

## Troubleshooting

### Backend fails to start

```bash
# Check backend logs
docker-compose logs backend

# Common issues:
# - Missing environment variables
# - Invalid Firebase credentials
# - Port 8000 already in use
```

### Frontend shows blank page

```bash
# Check frontend logs
docker-compose logs frontend

# Verify nginx config
docker-compose exec frontend nginx -t

# Check if build succeeded
docker-compose exec frontend ls -la /usr/share/nginx/html
```

### CORS Errors

Ensure `FRONTEND_URL` in backend matches your frontend URL exactly (including protocol and port).

### Container Health Checks Failing

```bash
# Check health status
docker-compose ps

# Manual health check
docker-compose exec backend python -c "import requests; print(requests.get('http://localhost:8000/api/health').json())"
docker-compose exec frontend wget --spider http://localhost/
```

## Cleanup

```bash
# Remove all containers, networks, and images
docker-compose down --rmi all --volumes --remove-orphans

# Remove only stopped containers
docker container prune

# Remove unused images
docker image prune -a

# Remove unused volumes
docker volume prune
```

## File Descriptions

### Production Files

- **backend/Dockerfile**: Multi-stage Python image with security hardening
- **frontend/crm_automation_FD/Dockerfile**: Multi-stage Node build → nginx serve
- **frontend/crm_automation_FD/nginx.conf**: SPA routing, caching, security headers
- **docker-compose.yml**: Production orchestration with health checks

### Development Files

- **backend/Dockerfile.dev**: Lightweight Python image with volume mounting
- **frontend/crm_automation_FD/Dockerfile.dev**: Node image with volume mounting
- **docker-compose.dev.yml**: Development orchestration with hot reload

## Security Considerations

1. **Non-root user**: Backend runs as `app` user (UID 1000)
2. **Read-only secrets**: Firebase credentials mounted read-only
3. **Security headers**: Nginx adds security headers
4. **No secrets in images**: All secrets via environment variables
5. **Health checks**: Both services have health endpoints