async function logout() {
    try {
        await api.logout();
        window.location.href = '/login';
    } catch (error) {
        console.error('Logout error:', error);
        window.location.href = '/login';
    }
}

// Check authentication on page load (non-blocking)
document.addEventListener('DOMContentLoaded', () => {
    const protectedRoutes = ['/dashboard', '/kt/new', '/kt/all'];
    const currentPath = window.location.pathname;
    
    if (protectedRoutes.some(route => currentPath.startsWith(route))) {
        // Check auth in background, don't block page loading
        api.getCurrentUser().then(response => {
            if (!response.ok) {
                window.location.href = '/login';
            }
        }).catch(error => {
            console.error('Auth check failed:', error);
            // Don't redirect on network errors, let the page load
            // Individual API calls will handle auth errors
        });
    }
});

