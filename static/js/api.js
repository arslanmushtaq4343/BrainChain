const API_BASE = '';

const api = {
    async request(endpoint, options = {}) {
        const url = `${API_BASE}${endpoint}`;
        const defaultOptions = {
            headers: {
                'Content-Type': 'application/json',
            },
            credentials: 'include',
        };
        
        const config = { ...defaultOptions, ...options };
        
        if (config.body && typeof config.body === 'object' && !(config.body instanceof FormData)) {
            config.body = JSON.stringify(config.body);
        }
        
        const response = await fetch(url, config);
        return response;
    },
    
    async register(username, email, password) {
        return this.request('/api/register', {
            method: 'POST',
            body: { username, email, password }
        });
    },
    
    async login(username, password) {
        return this.request('/api/login', {
            method: 'POST',
            body: { username, password }
        });
    },
    
    async logout() {
        return this.request('/api/logout', {
            method: 'POST'
        });
    },
    
    async getCurrentUser() {
        return this.request('/api/user');
    },
    
    async createKT(formData) {
        const url = `${API_BASE}/api/kt`;
        const response = await fetch(url, {
            method: 'POST',
            body: formData,
            credentials: 'include'
        });
        return response;
    },
    
    async getAllKTs(filters = {}) {
        const params = new URLSearchParams(filters);
        return this.request(`/api/kt?${params.toString()}`);
    },
    
    async getKT(ktId) {
        return this.request(`/api/kt/${ktId}`);
    },
    
    async updateKT(ktId, data) {
        return this.request(`/api/kt/${ktId}`, {
            method: 'PUT',
            body: data
        });
    },
    
    async deleteKT(ktId) {
        return this.request(`/api/kt/${ktId}`, {
            method: 'DELETE'
        });
    },
    
    async deleteKTs(ids = []) {
        return this.request('/api/kt/bulk-delete', {
            method: 'POST',
            body: { ids }
        });
    },
    
    async askAllKTs(question, language = 'english', ktIds = []) {
        return this.request('/api/kt/bulk-qa', {
            method: 'POST',
            body: { question, language, ids: ktIds }
        });
    },
    
    async summarizeKT(ktId, language = 'english') {
        return this.request(`/api/kt/${ktId}/summarize`, {
            method: 'POST',
            body: { language }
        });
    },
    
    async askQuestion(ktId, question, language = 'english') {
        return this.request(`/api/kt/${ktId}/qa`, {
            method: 'POST',
            body: { question, language }
        });
    },
    
    async createActionItem(ktId, data) {
        return this.request(`/api/kt/${ktId}/action-items`, {
            method: 'POST',
            body: data
        });
    },
    
    async updateActionItem(itemId, data) {
        return this.request(`/api/action-item/${itemId}`, {
            method: 'PUT',
            body: data
        });
    },
    
    async deleteActionItem(itemId) {
        return this.request(`/api/action-item/${itemId}`, {
            method: 'DELETE'
        });
    },
    
    async getStats() {
        return this.request('/api/stats');
    },
    
    async getTemplates() {
        return this.request('/api/templates');
    },
    
    async getTemplate(templateId) {
        return this.request(`/api/templates/${templateId}`);
    },
    
    async createTemplate(data) {
        return this.request('/api/templates', {
            method: 'POST',
            body: data
        });
    },
    
    async updateTemplate(templateId, data) {
        return this.request(`/api/templates/${templateId}`, {
            method: 'PUT',
            body: data
        });
    },
    
    async deleteTemplate(templateId) {
        return this.request(`/api/templates/${templateId}`, {
            method: 'DELETE'
        });
    },
    
    async getComments(ktId) {
        return this.request(`/api/kt/${ktId}/comments`);
    },
    
    async createResource(formData) {
        const url = `${API_BASE}/api/resources`;
        const response = await fetch(url, {
            method: 'POST',
            body: formData,
            credentials: 'include'
        });
        return response;
    },
    
    async getAllResources() {
        return this.request('/api/resources');
    },
    
    async getResource(resourceId) {
        return this.request(`/api/resources/${resourceId}`);
    },
    
    async updateResource(resourceId, formData) {
        const url = `${API_BASE}/api/resources/${resourceId}`;
        const response = await fetch(url, {
            method: 'PUT',
            body: formData,
            credentials: 'include'
        });
        return response;
    },
    
    async deleteResource(resourceId) {
        return this.request(`/api/resources/${resourceId}`, {
            method: 'DELETE'
        });
    },
    
    async getKTResources(ktId) {
        return this.request(`/api/kt/${ktId}/resources`);
    },
    
    async attachResourceToKT(ktId, resourceId) {
        return this.request(`/api/kt/${ktId}/resources`, {
            method: 'POST',
            body: { resource_id: resourceId }
        });
    },
    
    async detachResourceFromKT(ktId, resourceId) {
        return this.request(`/api/kt/${ktId}/resources/${resourceId}`, {
            method: 'DELETE'
        });
    },
    
    async getExcelSheets(resourceId) {
        return this.request(`/api/resources/${resourceId}/excel/sheets`);
    },
    
    async getExcelSheetData(resourceId, sheetName, maxRows = 1000) {
        const params = new URLSearchParams({ max_rows: maxRows });
        if (sheetName) params.append('sheet', sheetName);
        return this.request(`/api/resources/${resourceId}/excel/sheet?${params.toString()}`);
    },
    
    async askExcelQuestion(resourceId, question, sheetName = null, language = 'english', useRule = false) {
        return this.request(`/api/resources/${resourceId}/excel/qa`, {
            method: 'POST',
            body: { question, sheet_name: sheetName, language, use_rule: useRule }
        });
    },
    
    async saveExcelRule(resourceId, rule) {
        return this.request(`/api/resources/${resourceId}/excel/rule`, {
            method: 'PUT',
            body: { rule }
        });
    }
};

