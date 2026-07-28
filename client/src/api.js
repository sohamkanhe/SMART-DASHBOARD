import axios from 'axios';

const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:5001/api';

const api = axios.create({
  baseURL,
});

export const API_BASE_URL = baseURL;
export default api;
