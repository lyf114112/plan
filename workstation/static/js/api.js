window.workstationApi = {
  async request(path, options = {}) {
    const response = await fetch(path, {
      cache: 'no-store',
      ...options,
      headers: {
        ...(options.headers || {})
      }
    });
    let payload = null;
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
      payload = await response.json();
    } else {
      payload = { ok: response.ok, data: await response.text() };
    }
    if (!response.ok || payload.ok === false) {
      throw new Error((payload && payload.error) || ('请求失败：' + response.status));
    }
    return payload.data;
  },

  getJson(path) {
    return this.request(path);
  },

  async postFileBytes(path, file) {
    return this.request(path + '?filename=' + encodeURIComponent(file.name), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'X-File-Name': encodeURIComponent(file.name)
      },
      body: await file.arrayBuffer()
    });
  },

  post(path) {
    return this.request(path, { method: 'POST' });
  },

  batchIdFromUrl() {
    const params = new URLSearchParams(window.location.search);
    return params.get('batch_id') || params.get('id') || '';
  },

  formatError(error) {
    return error && error.message ? error.message : String(error || '未知错误');
  },

  withBatch(url, batchId) {
    return batchId ? (url + (url.includes('?') ? '&' : '?') + 'batch_id=' + encodeURIComponent(batchId)) : url;
  }
};
