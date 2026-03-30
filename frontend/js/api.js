/**
 * CampusPass — API Module
 * Fetch wrapper with JWT header injection and token management.
 */

const API_BASE = 'http://localhost:8000';

// ─── Token Management ───
function getAccessToken() {
    return localStorage.getItem('access_token');
}

function getRefreshToken() {
    return localStorage.getItem('refresh_token');
}

function setTokens(access, refresh) {
    localStorage.setItem('access_token', access);
    localStorage.setItem('refresh_token', refresh);
}

function clearTokens() {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('user_data');
}

function getUserData() {
    const data = localStorage.getItem('user_data');
    return data ? JSON.parse(data) : null;
}

function setUserData(data) {
    localStorage.setItem('user_data', JSON.stringify(data));
}

// ─── API Fetch Wrapper ───
async function api(endpoint, options = {}) {
    const url = `${API_BASE}${endpoint}`;
    const token = getAccessToken();

    const headers = {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
    };

    if (token) {
        headers['Authorization'] = `Bearer ${token}`;
    }

    const config = {
        ...options,
        headers,
    };

    if (options.body && typeof options.body === 'object') {
        config.body = JSON.stringify(options.body);
    }

    try {
        let response = await fetch(url, config);

        // If 401, try to refresh the token
        if (response.status === 401 && getRefreshToken()) {
            const refreshed = await refreshAccessToken();
            if (refreshed) {
                headers['Authorization'] = `Bearer ${getAccessToken()}`;
                config.headers = headers;
                response = await fetch(url, config);
            } else {
                clearTokens();
                window.location.href = 'login.html';
                return null;
            }
        }

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({}));
            throw new ApiError(
                errorData.detail || `Request failed with status ${response.status}`,
                response.status,
                errorData,
            );
        }

        return await response.json();
    } catch (error) {
        if (error instanceof ApiError) throw error;
        throw new ApiError(error.message || 'Network error', 0);
    }
}

// Custom API Error
class ApiError extends Error {
    constructor(message, status, data = {}) {
        super(message);
        this.name = 'ApiError';
        this.status = status;
        this.data = data;
    }
}

// Refresh token
async function refreshAccessToken() {
    try {
        const response = await fetch(`${API_BASE}/auth/refresh`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ refresh_token: getRefreshToken() }),
        });
        if (!response.ok) return false;
        const data = await response.json();
        setTokens(data.access_token, data.refresh_token);
        return true;
    } catch {
        return false;
    }
}

// ─── Convenience Methods ───
async function apiGet(endpoint) {
    return api(endpoint, { method: 'GET' });
}

async function apiPost(endpoint, body) {
    return api(endpoint, { method: 'POST', body });
}

async function apiPatch(endpoint, body) {
    return api(endpoint, { method: 'PATCH', body });
}

async function apiPut(endpoint, body) {
    return api(endpoint, { method: 'PUT', body });
}

async function apiDelete(endpoint) {
    return api(endpoint, { method: 'DELETE' });
}
