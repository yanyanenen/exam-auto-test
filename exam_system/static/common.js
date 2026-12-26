/* 公共前端工具：token 管理、统一 API 请求、消息与鉴权 */
function getToken() { return localStorage.getItem('exam_token') || ''; }
function getRole() { return localStorage.getItem('exam_role') || ''; }

async function api(path, method, body) {
  const headers = { 'Content-Type': 'application/json' };
  const token = getToken();
  if (token) headers['Authorization'] = 'Bearer ' + token;
  const resp = await fetch('/api' + path, {
    method: method || 'GET', headers,
    body: body ? JSON.stringify(body) : undefined
  });
  return resp.json();
}

function requireAuth(roles) {
  if (!getToken()) { location.href = '/index.html'; return false; }
  if (roles && roles.length && !roles.includes(getRole())) {
    location.href = '/home.html'; return false;
  }
  return true;
}

function setSession(data) {
  localStorage.setItem('exam_token', data.token);
  localStorage.setItem('exam_role', data.role);
  localStorage.setItem('exam_username', data.username);
  localStorage.setItem('exam_user_id', data.user_id);
}

function clearSession() {
  ['exam_token','exam_role','exam_username','exam_user_id'].forEach(k => localStorage.removeItem(k));
}

function showMsg(id, text, isError) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = text;
  el.className = isError ? 'msg error' : 'msg success';
  el.style.display = 'block';
}

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
}

// 统一拦截表单原生提交：所有表单均由各页面异步 submit 监听处理，
// 避免监听未注册或异步跳转时触发页面刷新、输入被清空
document.addEventListener('submit', e => e.preventDefault(), true);

// 页面脚本加载完成标记：由各页面内联脚本末尾置 true，供自动化测试确认监听已注册
window.__exam_page_ready = false;
