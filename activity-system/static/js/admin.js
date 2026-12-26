/* 管理端公共脚本：JSON 请求、消息提示与复制到剪贴板 */

function postJSON(url, data) {
    return fetch(url, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data || {})
    }).then(function (response) {
        return response.json().catch(function () {
            return {code: 'NETWORK', message: '服务响应异常'};
        });
    }).catch(function () {
        return {code: 'NETWORK', message: '网络连接失败'};
    });
}

function getJSON(url) {
    return fetch(url, {headers: {'Accept': 'application/json'}})
        .then(function (response) { return response.json(); })
        .catch(function () { return {code: 'NETWORK', message: '网络连接失败'}; });
}

function showToast(message, type) {
    var toast = document.getElementById('toast');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'toast';
        toast.style.cssText = 'position:fixed;left:50%;top:24px;transform:translateX(-50%);' +
            'padding:11px 22px;border-radius:10px;font-size:13.5px;z-index:99;' +
            'box-shadow:0 8px 24px rgba(31,63,99,.18);transition:all .2s;text-align:center';
        document.body.appendChild(toast);
    }
    toast.style.background = type === 'err' ? '#fdeaea' : '#e7f6ee';
    toast.style.color = type === 'err' ? '#b91c1c' : '#157347';
    toast.textContent = message;
    toast.style.opacity = '1';
    clearTimeout(toast._timer);
    toast._timer = setTimeout(function () { toast.style.opacity = '0'; }, 2400);
}

function copyText(text) {
    function fallback() {
        var area = document.createElement('textarea');
        area.value = text;
        area.style.position = 'fixed';
        area.style.opacity = '0';
        document.body.appendChild(area);
        area.select();
        try { document.execCommand('copy'); showToast('已复制到剪贴板'); }
        catch (error) { showToast('复制失败，请手动选择文本', 'err'); }
        document.body.removeChild(area);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () {
            showToast('已复制到剪贴板');
        }).catch(fallback);
    } else {
        fallback();
    }
}
