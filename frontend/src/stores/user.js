import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  headers: {
    'Content-Type': 'application/json'
  }
})

api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

export const useUserStore = defineStore('user', () => {
  const user = ref(JSON.parse(localStorage.getItem('user') || 'null'))
  const token = ref(localStorage.getItem('token') || '')

  const isLoggedIn = computed(() => !!token.value && !!user.value)

  async function login(username, password) {
    const response = await api.post('/login', { username, password })
    user.value = response.data.user
    token.value = response.data.access_token
    localStorage.setItem('token', token.value)
    localStorage.setItem('user', JSON.stringify(user.value))
    return response.data
  }

  async function register(username, password) {
    const response = await api.post('/register', { username, password })
    return response.data
  }

  function logout() {
    user.value = null
    token.value = ''
    localStorage.removeItem('token')
    localStorage.removeItem('user')
  }

  async function searchUsers(query) {
    const response = await api.get('/users/search', { params: { q: query } })
    return response.data
  }

  async function getMemos() {
    const response = await api.get('/memos')
    return response.data
  }

  async function createMemo(memoData) {
    const response = await api.post('/memos', memoData)
    return response.data
  }

  async function updateMemo(memoId, memoData) {
    const response = await api.put(`/memos/${memoId}`, memoData)
    return response.data
  }

  async function deleteMemo(memoId) {
    const response = await api.delete(`/memos/${memoId}`)
    return response.data
  }

  async function assignMemo(assignData) {
    const response = await api.post('/memos/assign', assignData)
    return response.data
  }

  async function getUserMemos(userId) {
    const response = await api.get(`/memos/user/${userId}`)
    return response.data
  }

  return {
    user,
    token,
    isLoggedIn,
    login,
    register,
    logout,
    searchUsers,
    getMemos,
    createMemo,
    updateMemo,
    deleteMemo,
    assignMemo,
    getUserMemos
  }
})
