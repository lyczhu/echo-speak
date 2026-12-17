import { createRouter, createWebHistory } from 'vue-router'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: () => import('./pages/Home.vue') },
    { path: '/onboard', component: () => import('./pages/Onboard.vue') },
    { path: '/drill/:sessionId', component: () => import('./pages/Drill.vue') },
    { path: '/review', component: () => import('./pages/Review.vue') },
    { path: '/library', component: () => import('./pages/Library.vue') },
    { path: '/settings', component: () => import('./pages/Settings.vue') },
  ],
})
