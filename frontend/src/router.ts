import { createRouter, createWebHistory } from 'vue-router'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: () => import('./pages/Home.vue') },
    { path: '/onboard', component: () => import('./pages/Onboard.vue') },
    { path: '/drill/:sessionId', component: () => import('./pages/Drill.vue') },
    { path: '/review', component: () => import('./pages/Review.vue') },
    { path: '/chat', component: () => import('./pages/Chat.vue') },
    { path: '/chat/:sessionId/report', component: () => import('./pages/ChatReport.vue') },
    { path: '/library', component: () => import('./pages/Library.vue') },
    { path: '/library/due', component: () => import('./pages/LibraryDue.vue') },
    { path: '/library/weak', component: () => import('./pages/LibraryWeak.vue') },
    { path: '/library/settled', component: () => import('./pages/LibrarySettled.vue') },
    { path: '/settings', component: () => import('./pages/Settings.vue') },
    { path: '/settings/stats', component: () => import('./pages/SettingsStats.vue') },
    { path: '/settings/level', component: () => import('./pages/SettingsLevel.vue') },
    { path: '/settings/pool', component: () => import('./pages/SettingsPool.vue') },
  ],
})
