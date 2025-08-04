# requirements.txt additions:
# fastapi
# uvicorn
# python-multipart
# authlib
# httpx
# python-jose[cryptography]
# python-dotenv

import os
from datetime import datetime, timedelta
from typing import Optional
import httpx
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from authlib.integrations.httpx_client import AsyncOAuth2Client
from jose import JWTError, jwt
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5174"],  # React app URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# JWT settings
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-here")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

# OAuth settings
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GITHUB_CLIENT_ID = os.getenv("GITHUB_CLIENT_ID")
GITHUB_CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET")

security = HTTPBearer()

class Token(BaseModel):
    access_token: str
    token_type: str

class User(BaseModel):
    id: str
    email: str
    name: str
    avatar_url: Optional[str] = None
    provider: str

class OAuthCallback(BaseModel):
    code: str
    state: Optional[str] = None

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
        return payload
    except JWTError:
        raise credentials_exception

@app.get("/auth/google")
async def google_login():
    """Initiate Google OAuth login"""
    client = AsyncOAuth2Client(
        GOOGLE_CLIENT_ID,
        redirect_uri="http://localhost:5174/auth/callback/google"
    )
    
    authorization_url, state = client.create_authorization_url(
        "https://accounts.google.com/o/oauth2/auth",
        scope=["openid", "email", "profile"]
    )
    
    return {"authorization_url": authorization_url, "state": state}

@app.get("/auth/github")
async def github_login():
    """Initiate GitHub OAuth login"""
    client = AsyncOAuth2Client(
        GITHUB_CLIENT_ID,
        redirect_uri="http://localhost:5174/auth/callback/github"
    )
    
    authorization_url, state = client.create_authorization_url(
        "https://github.com/login/oauth/authorize",
        scope=["user:email"]
    )
    
    return {"authorization_url": authorization_url, "state": state}

@app.post("/auth/callback/google")
async def google_callback(callback_data: OAuthCallback):
    """Handle Google OAuth callback"""
    try:
        client = AsyncOAuth2Client(
            GOOGLE_CLIENT_ID,
            GOOGLE_CLIENT_SECRET,
            redirect_uri="http://localhost:5174/auth/callback/google"
        )
        
        # Exchange code for token
        token = await client.fetch_token(
            "https://oauth2.googleapis.com/token",
            code=callback_data.code
        )
        
        # Get user info
        async with httpx.AsyncClient() as http_client:
            resp = await http_client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {token['access_token']}"}
            )
            user_data = resp.json()
        
        user = User(
            id=user_data["id"],
            email=user_data["email"],
            name=user_data["name"],
            avatar_url=user_data.get("picture"),
            provider="google"
        )

        print("User data from Google:", user.avatar_url)
        
        # Create JWT token
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = create_access_token(
            data={"sub": user.id, "email": user.email, "provider": "google"},
            expires_delta=access_token_expires
        )
        
        return {"access_token": access_token, "token_type": "bearer", "user": user}
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/auth/callback/github")
async def github_callback(callback_data: OAuthCallback):
    """Handle GitHub OAuth callback"""
    try:
        client = AsyncOAuth2Client(
            GITHUB_CLIENT_ID,
            GITHUB_CLIENT_SECRET,
            redirect_uri="http://localhost:5174/auth/callback/github"
        )
        
        # Exchange code for token
        token = await client.fetch_token(
            "https://github.com/login/oauth/access_token",
            code=callback_data.code
        )
        
        # Get user info
        async with httpx.AsyncClient() as http_client:
            # Get user profile
            user_resp = await http_client.get(
                "https://api.github.com/user",
                headers={"Authorization": f"Bearer {token['access_token']}"}
            )
            user_data = user_resp.json()

            
            # Get user email (might be private)
            email_resp = await http_client.get(
                "https://api.github.com/user/emails",
                headers={"Authorization": f"Bearer {token['access_token']}"}
            )
            emails = email_resp.json()
            primary_email = next((email["email"] for email in emails if email["primary"]), None)
        
        user = User(
            id=str(user_data["id"]),
            email=primary_email or user_data.get("email", ""),
            name=user_data.get("name") or user_data["login"],
            avatar_url=user_data.get("avatar_url"),
            provider="github"
        )

        print("User data from GitHub:", user.avatar_url)
        
        # Create JWT token
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = create_access_token(
            data={"sub": user.id, "email": user.email, "provider": "github"},
            expires_delta=access_token_expires
        )
        
        return {"access_token": access_token, "token_type": "bearer", "user": user}
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    """Get current user info"""
    return current_user

@app.post("/auth/logout")
async def logout():
    """Logout endpoint (client should remove token)"""
    return {"message": "Logged out successfully"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)