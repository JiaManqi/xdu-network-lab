/* 参与端公共脚本：JSON 请求、结果提示与表单校验 */

function postJSON(url, data) {
    return fetch(url, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data || {})
    }).then(function (response) {
        return response.json().catch(function () {
            return {code: 'NETWORK', message: '服务响应异常，请稍后重试'};
        });
    }).catch(function () {
        return {code: 'NETWORK', message: '网络连接失败，请检查网络后重试'};
    });
}

function getJSON(url) {
    return fetch(url, {headers: {'Accept': 'application/json'}})
        .then(function (response) { return response.json(); })
        .catch(function () { return {code: 'NETWORK', message: '网络连接失败'}; });
}

function escapeHtml(text) {
    return String(text === undefined || text === null ? '' : text)
        .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

function showToast(message, type) {
    var toast = document.getElementById('toast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'toast';
        toast.style.cssText = 'position:fixed;left:50%;top:26px;transform:translateX(-50%);' +
            'padding:11px 20px;border-radius:10px;font-size:13.5px;z-index:99;' +
            'box-shadow:0 8px 24px rgba(31,63,99,.18);transition:opacity .2s;max-width:88vw;text-align:center';
        document.body.appendChild(toast);
    }
    toast.style.background = type === 'err' ? '#fdeaea' : '#e7f6ee';
    toast.style.color = type === 'err' ? '#b91c1c' : '#157347';
    toast.textContent = message;
    toast.style.opacity = '1';
    clearTimeout(toast._timer);
    toast._timer = setTimeout(function () { toast.style.opacity = '0'; }, 2600);
}

function setFieldError(input, message) {
    var field = input.closest('.field');
    if (!field) { return; }
    var tip = field.querySelector('.error-text');
    if (message) {
        field.classList.add('has-error');
        if (tip) { tip.textContent = message; tip.style.display = 'block'; }
    } else {
        field.classList.remove('has-error');
        if (tip) { tip.style.display = 'none'; }
    }
}

function validPhone(value) {
    return /^1[3-9]\d{9}$/.test(String(value || '').trim());
}

function validName(value) {
    var name = String(value || '').trim();
    return name.length >= 2 && name.length <= 20;
}
