/* 签到大屏脚本：动态二维码刷新与实时统计轮询 */

(function () {
    var board = window.BOARD || {};
    var leftBox = document.getElementById('left');
    var countdown = document.getElementById('countdown');
    var qrBox = document.getElementById('qr');

    function refreshToken() {
        getJSON('/api/admin/activities/' + board.activityId + '/sign-token').then(function (res) {
            if (res.code !== 0) { return; }
            qrBox.innerHTML = res.data.svg;
            if (board.dynamic) {
                left = res.data.expires_in;
                if (document.getElementById('left')) {
                    document.getElementById('left').textContent = left;
                } else if (countdown) {
                    countdown.innerHTML = '二维码有效期 <b id="left">' + left + '</b> 秒后刷新';
                }
            }
            renderStats(res.data.stats);
        });
    }

    var left = board.ttl || 0;

    function tick() {
        if (!board.dynamic) { return; }
        left -= 1;
        var label = document.getElementById('left');
        if (label) { label.textContent = left > 0 ? left : 0; }
        if (left <= 0) {
            left = board.ttl;
            refreshToken();
        }
    }

    function renderStats(stats) {
        if (!stats) { return; }
        var registered = document.getElementById('stat-registered');
        var checked = document.getElementById('stat-checked');
        var rate = document.getElementById('stat-rate');
        if (registered) { registered.innerHTML = stats.registered + '<small>人</small>'; }
        if (checked) { checked.innerHTML = stats.checked + '<small>人</small>'; }
        if (rate) { rate.innerHTML = stats.rate + '<small>%</small>'; }
        var recent = document.getElementById('recent');
        if (recent && stats.recent && stats.recent.length) {
            recent.innerHTML = stats.recent.map(function (item) {
                var name = item.masked + (item.distance ? ' · 距会场 ' + item.distance + ' 米' : '');
                return '<div class="recent-item"><span class="name">' + name +
                    '</span><span class="time">' + item.time + '</span></div>';
            }).join('');
        }
    }

    setInterval(tick, 1000);
    setInterval(function () {
        getJSON('/api/admin/activities/' + board.activityId + '/sign-stats').then(function (res) {
            if (res.code === 0) { renderStats(res.data); }
        });
    }, 5000);
})();
