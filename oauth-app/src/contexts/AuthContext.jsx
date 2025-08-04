import React, { createContext, useContext, useState, useEffect } from 'react';
import axios from 'axios';

const AuthContext = createContext();

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};


export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [token, setToken] = useState(localStorage.getItem('token'));

  const api = axios.create({
    baseURL: 'http://localhost:8000',
  });

  // Add token to requests
  api.interceptors.request.use((config) => {
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  });

  // Handle token expiry
  api.interceptors.response.use(
    (response) => response,
    (error) => {
      if (error.response?.status === 401) {
        logout();
      }
      return Promise.reject(error);
    }
  );

  useEffect(() => {
    if (token) {
      getCurrentUser();
    } else {
      setLoading(false);
    }
  }, [token]);

  const getCurrentUser = async () => {
    try {
      const response = await api.get('/auth/me');
      setUser(response.data);
      console.log('Current user:', response.data);
    } catch (error) {
      console.error('Error getting current user:', error);
      logout();
    } finally {
      setLoading(false);
    }
  };

  const loginWithGoogle = async () => {
    try {
      const response = await api.get('/auth/google');
      window.location.href = response.data.authorization_url;
    } catch (error) {
      console.error('Error initiating Google login:', error);
    }
  };

  const loginWithGitHub = async () => {
    try {
      const response = await api.get('/auth/github');
      window.location.href = response.data.authorization_url;
    } catch (error) {
      console.error('Error initiating GitHub login:', error);
    }
  };

  const handleOAuthCallback = async (provider, code, state) => {
    try {
      const response = await api.post(`/auth/callback/${provider}`, {
        code,
        state,
      });

      const { access_token, user: userData } = response.data;
      localStorage.setItem('token', access_token);
      setToken(access_token);
      setUser(userData);
      
      return true;
    } catch (error) {
      console.error('OAuth callback error:', error);
      return false;
    }
  };

  const logout = () => {
    localStorage.removeItem('token');
    setToken(null);
    setUser(null);
  };

  const value = {
    user,
    loading,
    loginWithGoogle,
    loginWithGitHub,
    handleOAuthCallback,
    logout,
    isAuthenticated: !!user,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};
export default AuthProvider;