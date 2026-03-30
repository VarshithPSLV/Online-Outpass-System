/**
 * CampusPass — Auth Module
 * Login handler, token management, role detection, redirect logic.
 */

// Check if user is authenticated
function isAuthenticated() {
    return !!getAccessToken();
}

// Get current user role
function getCurrentRole() {
    const userData = getUserData();
    return userData ? userData.role : null;
}

// Redirect based on role
function redirectByRole(role) {
    const routes = {
        'STUDENT': 'dashboard.html',
        'CARETAKER': 'caretaker.html',
        'WARDEN': 'warden.html',
        'SECURITY': 'gate.html',
    };
    window.location.href = routes[role] || 'login.html';
}

// Login handler
async function handleLogin(collegeId, password) {
    try {
        const data = await apiPost('/auth/login', {
            college_id: collegeId,
            password: password,
        });

        setTokens(data.access_token, data.refresh_token);
        setUserData({
            user_id: data.user_id,
            role: data.role,
            full_name: data.full_name,
            college_id: data.college_id,
        });

        return data;
    } catch (error) {
        throw error;
    }
}

// Logout
function logout() {
    clearTokens();
    window.location.href = 'login.html';
}

// Auth guard — redirect to login if not authenticated
function requireAuth(allowedRoles = []) {
    if (!isAuthenticated()) {
        window.location.href = 'login.html';
        return false;
    }

    if (allowedRoles.length > 0) {
        const role = getCurrentRole();
        if (!allowedRoles.includes(role)) {
            redirectByRole(role);
            return false;
        }
    }

    return true;
}
