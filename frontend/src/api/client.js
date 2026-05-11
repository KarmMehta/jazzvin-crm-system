import axios from 'axios'

const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api'

export const api = axios.create({
  baseURL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 60000,
})

export const LeadsAPI = {
  list: (params = {}) => api.get('/leads/', { params }).then((r) => r.data),
  get: (id) => api.get(`/leads/${id}/`).then((r) => r.data),
  setStage: (id, pipeline_stage) =>
    api.patch(`/leads/${id}/stage/`, { pipeline_stage }).then((r) => r.data),
  enrich: (id) => api.post(`/leads/${id}/enrich/`).then((r) => r.data),
  enrichPending: () => api.post('/leads/enrich-pending/').then((r) => r.data),
  sendWhatsapp: (id) => api.post(`/leads/${id}/send-whatsapp/`).then((r) => r.data),
  sendEmail: (id, override = {}) =>
    api.post(`/leads/${id}/send-email/`, override).then((r) => r.data),
  outreach: (id) => api.post(`/leads/${id}/outreach/`).then((r) => r.data),
  outreachPending: () => api.post('/leads/outreach-pending/').then((r) => r.data),
  uploadCSV: (file) => {
    const form = new FormData()
    form.append('file', file)
    return api
      .post('/leads/upload-csv/', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      .then((r) => r.data)
  },
  activities: (id) => api.get(`/leads/${id}/activities/`).then((r) => r.data),
}

export const PIPELINE_STAGES = [
  { value: 'new', label: 'New' },
  { value: 'contacted', label: 'Contacted' },
  { value: 'replied', label: 'Replied' },
  { value: 'interested', label: 'Interested' },
  { value: 'converted', label: 'Converted' },
]
