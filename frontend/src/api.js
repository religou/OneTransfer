let csrfToken = '';

export function setCsrfToken(token) {
  csrfToken = token || '';
}

export function qs(params) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      search.append(key, value);
    }
  });
  const text = search.toString();
  return text ? `?${text}` : '';
}

export async function api(path, options = {}) {
  const opts = { ...options };
  const headers = { ...(opts.headers || {}) };
  const method = (opts.method || 'GET').toUpperCase();
  if (opts.body !== undefined && !(opts.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(opts.body);
  }
  if (method !== 'GET' && method !== 'HEAD' && csrfToken) {
    headers['X-CSRF-Token'] = csrfToken;
  }
  opts.headers = headers;
  opts.credentials = 'same-origin';

  const res = await fetch(path, opts);
  const contentType = res.headers.get('content-type') || '';
  let data = null;
  if (contentType.includes('application/json')) {
    data = await res.json();
  }
  if (!res.ok) {
    const err = new Error((data && data.error) || `请求失败（${res.status}）`);
    err.status = res.status;
    if (res.status === 401 && !path.startsWith('/api/auth/login')) {
      if (window.location.pathname !== '/login') {
        window.location.href = '/login';
      }
      err.silent = true;
    }
    throw err;
  }
  return data;
}

export async function uploadFile(studyId, channel, file, remark) {
  const form = new FormData();
  form.append('file', file);
  if (remark) form.append('remark', remark);
  const res = await fetch(`/api/studies/${studyId}/channels/${channel}/files`, {
    method: 'POST',
    body: form,
    credentials: 'same-origin',
    headers: { 'X-CSRF-Token': csrfToken },
  });
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    throw new Error((data && data.error) || `上传失败（${res.status}）`);
  }
  return data;
}

export async function downloadVersion(versionId, filename) {
  const res = await fetch(`/api/file-versions/${versionId}/download`, {
    credentials: 'same-origin',
  });
  if (!res.ok) {
    let msg = `下载失败（${res.status}）`;
    try {
      const data = await res.json();
      if (data && data.error) msg = data.error;
    } catch {
      // keep default message
    }
    throw new Error(msg);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
