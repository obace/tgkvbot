import { createRouter, createWebHistory } from 'vue-router'
import { getToken } from './api'
import LoginView from './views/LoginView.vue'
import AdminLayout from './layouts/AdminLayout.vue'
import DashboardView from './views/DashboardView.vue'
import CodesView from './views/CodesView.vue'
import ClaimsView from './views/ClaimsView.vue'
import BlacklistView from './views/BlacklistView.vue'
import SettingsView from './views/SettingsView.vue'
import SecurityView from './views/SecurityView.vue'

const routes = [
  { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
  {
    path: '/',
    component: AdminLayout,
    children: [
      { path: '', name: 'dashboard', component: DashboardView },
      { path: 'codes', name: 'codes', component: CodesView },
      { path: 'claims', name: 'claims', component: ClaimsView },
      { path: 'blacklist', name: 'blacklist', component: BlacklistView },
      { path: 'settings', name: 'settings', component: SettingsView },
      { path: 'security', name: 'security', component: SecurityView },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  if (!to.meta.public && !getToken()) {
    return { name: 'login' }
  }
  if (to.name === 'login' && getToken()) {
    return { name: 'dashboard' }
  }
})

export default router
