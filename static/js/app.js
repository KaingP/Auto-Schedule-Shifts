// Client-side Application Controller for Hùng Vương Concert Scheduler

document.addEventListener('DOMContentLoaded', () => {
    initTabs();
    initEventListeners();
    loadCurrentSchedule();
    loadProtocols();
});

let globalScheduleData = null;
let globalShifts = [];
let globalMembers = [];
let deptChartInstance = null;
let jobChartInstance = null;

// Tab Switching
function initTabs() {
    const navItems = document.querySelectorAll('.nav-item');
    const tabContents = document.querySelectorAll('.tab-content');
    const pageTitle = document.getElementById('pageTitle');

    const titles = {
        'tab-schedule': 'Lịch Trực Toàn Bộ Các Ngày Trong Tuần',
        'tab-optimizer': 'Tinh Chỉnh Tham Số & Tối Ưu Hóa (OR-Tools)',
        'tab-analytics': 'Báo Cáo Thống Kê & Phân Tích Hiệu Suất Nhân Sự',
        'tab-audit': 'Kiểm Tra Tính Hợp Lệ & Thẩm Định Quy Chuẩn',
        'tab-contingency': 'Quản Lý Ca Vắng, Đi Trễ & Nhân Sự Dự Phòng',
        'tab-protocols': 'Quy Trình Quản Trị Nhân Sự & Dự Trù Rủi Ro (Nhiệm Vụ 2)'
    };

    navItems.forEach(item => {
        item.addEventListener('click', () => {
            const targetTab = item.getAttribute('data-tab');
            navItems.forEach(n => n.classList.remove('active'));
            tabContents.forEach(t => t.classList.remove('active'));

            item.classList.add('active');
            const targetEl = document.getElementById(targetTab);
            if (targetEl) targetEl.classList.add('active');

            if (pageTitle && titles[targetTab]) {
                pageTitle.textContent = titles[targetTab];
            }
        });
    });
}

function initEventListeners() {
    // Quick optimize button
    document.getElementById('btnQuickOptimize')?.addEventListener('click', () => {
        runOptimizerWithParams({});
    });

    // Optimizer Form
    document.getElementById('optimizerForm')?.addEventListener('submit', (e) => {
        e.preventDefault();
        const minShifts = document.getElementById('cfgMinShifts').value;
        const maxShifts = document.getElementById('cfgMaxShifts').value;
        const maxDaily = document.getElementById('cfgMaxDaily').value;
        
        const activeTypes = [];
        if (document.getElementById('chkPhong').checked) activeTypes.push('Phong');
        if (document.getElementById('chkNgoai').checked) activeTypes.push('Ngoai');

        const customDemands = {};
        document.querySelectorAll('.shift-demand-input').forEach(inp => {
            const sId = inp.getAttribute('data-shift-id');
            const val = parseInt(inp.value);
            if (!isNaN(val)) customDemands[sId] = val;
        });

        runOptimizerWithParams({
            min_shifts: minShifts,
            max_shifts: maxShifts,
            max_shifts_per_day: maxDaily,
            active_types: activeTypes,
            custom_demands: customDemands
        });
    });

    // Filter Listeners
    document.querySelectorAll('#channelFilter .filter-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('#channelFilter .filter-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            renderScheduleCards();
        });
    });

    document.getElementById('dayFilter')?.addEventListener('change', renderScheduleCards);
    document.getElementById('memberSearchInput')?.addEventListener('input', renderScheduleCards);

    // Swap Validation
    document.getElementById('btnValidateSwap')?.addEventListener('click', handleValidateSwap);

    // Protocols Sub-tabs
    document.querySelectorAll('.p-nav-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.p-nav-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            renderProtocolSection(btn.getAttribute('data-sec'));
        });
    });
}

// Load Initial Schedule
async function loadCurrentSchedule() {
    try {
        const [resSched, resShifts, resMembers] = await Promise.all([
            fetch('/api/schedule/current').then(r => r.json()),
            fetch('/api/shifts').then(r => r.json()),
            fetch('/api/members').then(r => r.json())
        ]);

        if (resShifts.success) globalShifts = resShifts.shifts;
        if (resMembers.success) globalMembers = resMembers.members;

        if (resSched.success) {
            globalScheduleData = resSched.result;
            populateUI();
        }
    } catch (err) {
        console.error('Error loading schedule:', err);
    }
}

// Run Optimizer API
async function runOptimizerWithParams(params) {
    const btn = document.getElementById('btnRunOptimizer');
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-circle-notch fa-spin"></i> Đang giải mô hình CP-SAT...';
    }

    try {
        const res = await fetch('/api/schedule/run', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(params)
        });
        const data = await res.json();
        if (data.success) {
            globalScheduleData = data.result;
            populateUI();
            alert('🎉 Tối ưu hóa lịch trực thành công! File Excel đã được cập nhật.');
        } else {
            alert('❌ Lỗi: ' + (data.message || 'Không thể giải bài toán'));
        }
    } catch (e) {
        alert('Lỗi kết nối server: ' + e.message);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = '<i class="fa-solid fa-play"></i> Thực Thi Thuật Toán Phân Ca Tối Ưu (Google OR-Tools)';
        }
    }
}

function populateUI() {
    if (!globalScheduleData) return;

    renderScheduleCards();
    renderShiftDemandConfig();
    renderKPIs();
    renderCharts();
    renderMemberTable();
    renderAuditResults();
    renderContingencyUI();
}

// Render Schedule Grid Cards
function renderScheduleCards() {
    const container = document.getElementById('scheduleGrid');
    if (!container || !globalScheduleData) return;

    const channelFilter = document.querySelector('#channelFilter .filter-btn.active')?.getAttribute('data-filter') || 'all';
    const dayFilter = document.getElementById('dayFilter')?.value || 'all';
    const searchQuery = (document.getElementById('memberSearchInput')?.value || '').toLowerCase().trim();

    const shifts = globalScheduleData.assigned_shifts || [];

    const filtered = shifts.filter(s => {
        if (channelFilter !== 'all' && s.type !== channelFilter) return false;
        if (dayFilter !== 'all' && s.day !== dayFilter) return false;
        if (searchQuery) {
            const inShiftId = s.shift_id.toLowerCase().includes(searchQuery);
            const inLocation = s.location.toLowerCase().includes(searchQuery);
            const inMembers = s.assigned_members.some(m => 
                m.name.toLowerCase().includes(searchQuery) || 
                m.department.toLowerCase().includes(searchQuery) ||
                m.phone.includes(searchQuery)
            );
            if (!inShiftId && !inLocation && !inMembers) return false;
        }
        return true;
    });

    if (filtered.length === 0) {
        container.innerHTML = `<div class="loading-spinner"><i class="fa-solid fa-folder-open"></i> Không tìm thấy ca trực nào phù hợp với bộ lọc.</div>`;
        return;
    }

    let html = '';
    filtered.forEach(s => {
        const isPhong = s.type === 'Phong';
        const typeClass = isPhong ? 'phong' : 'ngoai';
        const typeBadge = isPhong ? 'Phòng Thanh Niên' : 'Điểm Bán Ngoài';

        let membersHtml = '';
        s.assigned_members.forEach(m => {
            let deptClass = 'dept-su-kien';
            if (m.department.includes('Nhân sự')) deptClass = 'dept-nhan-su';
            else if (m.department.includes('Truyền thông')) deptClass = 'dept-truyen-thong';
            else if (m.department.includes('Tài chính')) deptClass = 'dept-tai-chinh';
            else if (m.department.includes('Hậu cần')) deptClass = 'dept-hau-can';

            const star = m.is_committed ? `<i class="fa-solid fa-star star-commit" title="Khung giờ cam kết"></i>` : '';

            membersHtml += `
                <div class="member-chip">
                    <span class="member-name">
                        <i class="fa-solid fa-user"></i> ${m.name} ${star}
                    </span>
                    <span class="member-dept-tag ${deptClass}">${m.department.replace('Ban ', '')}</span>
                </div>
            `;
        });

        html += `
            <div class="shift-card ${typeClass}">
                <div class="shift-card-header">
                    <span class="shift-id-tag">${s.shift_id}</span>
                    <span class="shift-badge ${typeClass}">${typeBadge}</span>
                </div>
                <div class="shift-time-box">
                    <i class="fa-solid fa-clock"></i> ${s.day} (${s.date}) | ${s.slot}
                </div>
                <div class="shift-location">
                    <i class="fa-solid fa-location-dot"></i> ${s.location} &bull; Trưởng ca: <strong>${s.shift_leader || 'Chưa định'}</strong>
                </div>
                <div class="shift-members-list">
                    <div style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-muted); margin-bottom:4px;">
                        <span>Đã phân: <strong>${s.assigned_count}/${s.required_count}</strong></span>
                        <span style="color:${s.is_filled ? '#34D399':'#F87171'}">${s.is_filled ? '✓ Đủ định mức' : '! Cần thêm'}</span>
                    </div>
                    ${membersHtml}
                </div>
            </div>
        `;
    });

    container.innerHTML = html;
}

// Render Demand Config Inputs
function renderShiftDemandConfig() {
    const list = document.getElementById('shiftDemandList');
    if (!list || !globalShifts.length) return;

    let html = '';
    globalShifts.slice(0, 20).forEach(s => {
        html += `
            <div class="demand-item">
                <div class="demand-info">
                    <h5>${s.shift_id} - ${s.day} (${s.slot})</h5>
                    <p>${s.type_label} - ${s.location}</p>
                </div>
                <div class="demand-control">
                    <label style="font-size:11px; color:var(--text-muted)">Yêu cầu:</label>
                    <input type="number" class="custom-input shift-demand-input" data-shift-id="${s.shift_id}" value="${s.required_count}" min="1" max="8">
                </div>
            </div>
        `;
    });
    list.innerHTML = html;
}

// Render KPIs
function renderKPIs() {
    const summary = globalScheduleData.summary || {};
    const audit = globalScheduleData.audit_results || {};

    document.getElementById('kpiTotalMembers').textContent = summary.total_members || 50;
    document.getElementById('kpiTotalShifts').textContent = summary.total_active_shifts || 70;
    document.getElementById('kpiAvgShifts').textContent = (summary.avg_shifts_per_member || 3.2).toFixed(1);
    document.getElementById('kpiFairness').textContent = `${audit.fairness_metrics?.fairness_score || 96}%`;
}

// Render Charts
function renderCharts() {
    const memberStats = globalScheduleData.member_stats || [];
    
    // 1. Department distribution
    const deptMap = {};
    memberStats.forEach(m => {
        deptMap[m.department] = (deptMap[m.department] || 0) + m.total_shifts;
    });

    const deptCtx = document.getElementById('deptChart')?.getContext('2d');
    if (deptCtx) {
        if (deptChartInstance) deptChartInstance.destroy();
        deptChartInstance = new Chart(deptCtx, {
            type: 'bar',
            data: {
                labels: Object.keys(deptMap).map(d => d.replace('Ban ', '')),
                datasets: [{
                    label: 'Tổng Ca Trực Phân Bổ',
                    data: Object.values(deptMap),
                    backgroundColor: ['#3B82F6', '#10B981', '#F59E0B', '#8B5CF6', '#EF4444'],
                    borderRadius: 8
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    x: { ticks: { color: '#9CA3AF' }, grid: { display: false } },
                    y: { ticks: { color: '#9CA3AF' }, grid: { color: 'rgba(255,255,255,0.05)' } }
                }
            }
        });
    }

    // 2. Demographic Job distribution
    const jobMap = {};
    memberStats.forEach(m => {
        const j = m.job || 'Học sinh ( Cấp 3 )';
        jobMap[j] = (jobMap[j] || 0) + 1;
    });

    const jobCtx = document.getElementById('jobChart')?.getContext('2d');
    if (jobCtx) {
        if (jobChartInstance) jobChartInstance.destroy();
        jobChartInstance = new Chart(jobCtx, {
            type: 'doughnut',
            data: {
                labels: Object.keys(jobMap),
                datasets: [{
                    data: Object.values(jobMap),
                    backgroundColor: ['#60A5FA', '#34D399', '#FBBF24', '#A78BFA'],
                    borderWidth: 0
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { position: 'bottom', labels: { color: '#9CA3AF', boxWidth: 12 } }
                }
            }
        });
    }
}

// Render Member Directory Table
function renderMemberTable() {
    const tbody = document.getElementById('memberTableBody');
    if (!tbody || !globalScheduleData) return;

    const stats = globalScheduleData.member_stats || [];
    let html = '';
    stats.forEach(m => {
        const standbyBadge = m.is_standby ? 
            `<span style="color:#34D399; font-weight:600;"><i class="fa-solid fa-circle-check"></i> Có</span>` : 
            `<span style="color:#9CA3AF">Không</span>`;

        html += `
            <tr>
                <td><strong>${m.member_id}</strong></td>
                <td><strong>${m.name}</strong></td>
                <td>${m.department}</td>
                <td>${m.job}</td>
                <td>${m.phone}</td>
                <td>${standbyBadge}</td>
                <td><span style="font-weight:700; color:#60A5FA">${m.total_shifts}</span></td>
                <td>${m.total_hours}h</td>
                <td>${m.phong_shifts}</td>
                <td>${m.ngoai_shifts}</td>
                <td><span style="color:#FBBF24; font-weight:700">${m.committed_matched}</span></td>
            </tr>
        `;
    });
    tbody.innerHTML = html;
}

// Render Audit Results
function renderAuditResults() {
    const audit = globalScheduleData.audit_results || {};
    const grid = document.getElementById('auditChecklistGrid');
    if (!grid) return;

    const items = [
        {
            title: 'Chống Xung Đột Trùng Ca (Ca Trong vs Ca Ngoài)',
            desc: `Đã kiểm tra ${globalScheduleData.assigned_shifts?.length} ca trực. Phát hiện: ${audit.conflict_count} vi phạm.`,
            passed: audit.conflict_count === 0
        },
        {
            title: 'Tuân Thủ Lịch Rảnh Cá Nhân Đã Đăng Ký',
            desc: `100% thành viên chỉ được phân bổ vào các khung giờ đã đăng ký rảnh. Phát hiện: ${audit.availability_violation_count} vi phạm.`,
            passed: audit.availability_violation_count === 0
        },
        {
            title: 'Quy Tắc Không Để Phòng Bán Trống',
            desc: `Phòng Thanh Niên THPT Chuyên Hùng Vương luôn có người trực liên tục. Số ca trống: ${audit.empty_room_count}.`,
            passed: audit.empty_room_count === 0
        },
        {
            title: 'Giới Hạn Khối Lượng Trực Hàng Ngày (<=2 ca/ngày)',
            desc: `Đảm bảo sức khỏe và lịch học của thành viên học sinh/sinh viên. Phát hiện: ${audit.daily_overload_count} ca quá tải.`,
            passed: audit.daily_overload_count === 0
        }
    ];

    let html = '';
    items.forEach(it => {
        html += `
            <div class="audit-card">
                <div class="audit-status-icon ${it.passed ? 'pass' : 'fail'}">
                    <i class="fa-solid ${it.passed ? 'fa-circle-check' : 'fa-circle-xmark'}"></i>
                </div>
                <div class="audit-info">
                    <h5>${it.title}</h5>
                    <p>${it.desc}</p>
                </div>
            </div>
        `;
    });
    grid.innerHTML = html;
}

// Render Contingency Matrix UI
function renderContingencyUI() {
    const list = document.getElementById('contingencyList');
    const swapShiftSel = document.getElementById('swapShiftSelect');
    const swapMemSel = document.getElementById('swapMemberSelect');

    const matrix = globalScheduleData.contingency_matrix || [];
    if (!list) return;

    let html = '';
    let shiftOptions = '<option value="">-- Chọn ca trực --</option>';

    matrix.forEach(item => {
        shiftOptions += `<option value="${item.shift_id}">${item.shift_id} - ${item.day} ${item.slot} (${item.type_label})</option>`;

        let backupTags = '';
        (item.backup_candidates || []).forEach(b => {
            const prioClass = b.is_standby ? 'priority' : '';
            const star = b.is_standby ? '⚡ ' : '';
            backupTags += `<span class="backup-tag ${prioClass}">${star}${b.name} (${b.phone})</span>`;
        });

        html += `
            <div class="contingency-item">
                <div class="contingency-shift-title">
                    <span><strong>${item.shift_id}</strong> &bull; ${item.day} (${item.slot}) - ${item.type_label}</span>
                    <span style="font-size:11px; color:#34D399">${item.total_available_backups} người rảnh</span>
                </div>
                <div style="font-size:11.5px; color:var(--text-muted); margin-bottom:6px;">
                    Đang trực: ${item.current_assigned.join(', ')}
                </div>
                <div class="backup-pool-tags">
                    ${backupTags || '<span style="font-size:11px; color:#EF4444">Không có nhân sự rảnh dự phòng</span>'}
                </div>
            </div>
        `;
    });

    list.innerHTML = html;
    if (swapShiftSel) swapShiftSel.innerHTML = shiftOptions;

    if (swapMemSel && globalMembers.length) {
        let memOptions = '<option value="">-- Chọn thành viên dự phòng --</option>';
        globalMembers.forEach(m => {
            memOptions += `<option value="${m.member_id}">${m.name} (${m.department})</option>`;
        });
        swapMemSel.innerHTML = memOptions;
    }
}

// Swap Validation Action
async function handleValidateSwap() {
    const shiftId = document.getElementById('swapShiftSelect')?.value;
    const memberId = document.getElementById('swapMemberSelect')?.value;
    const msgEl = document.getElementById('swapResultMsg');

    if (!shiftId || !memberId) {
        if (msgEl) {
            msgEl.className = 'swap-msg error';
            msgEl.textContent = 'Vui lòng chọn cả ca trực và thành viên cần thay thế.';
        }
        return;
    }

    try {
        const res = await fetch('/api/swap', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ shift_id: shiftId, member2_id: memberId })
        });
        const data = await res.json();
        if (msgEl) {
            if (data.success) {
                msgEl.className = 'swap-msg success';
                msgEl.textContent = data.message;
            } else {
                msgEl.className = 'swap-msg error';
                msgEl.textContent = data.message;
            }
        }
    } catch (e) {
        if (msgEl) {
            msgEl.className = 'swap-msg error';
            msgEl.textContent = 'Lỗi kết nối kiểm tra: ' + e.message;
        }
    }
}

// Load Protocols & Task 2 Data
let protocolsData = null;
async function loadProtocols() {
    try {
        const res = await fetch('/api/protocols');
        const data = await res.json();
        if (data.success) {
            protocolsData = data.protocols;
            renderProtocolSection('sec-1');
        }
    } catch (e) {
        console.error('Error loading protocols:', e);
    }
}

function renderProtocolSection(secKey) {
    const body = document.getElementById('protocolBody');
    if (!body || !protocolsData) return;

    let html = '';
    if (secKey === 'sec-1') {
        const m1 = protocolsData.muc_1;
        html += `<div class="protocol-section"><h3>${m1.title}</h3>`;
        m1.steps.forEach(s => {
            html += `
                <div class="protocol-card">
                    <h4>${s.name}</h4>
                    <p>${s.desc}</p>
                </div>
            `;
        });
        html += `</div>`;
    } else if (secKey === 'sec-2') {
        const m2 = protocolsData.muc_2;
        html += `<div class="protocol-section"><h3>${m2.title}</h3>`;
        m2.principles.forEach((p, idx) => {
            html += `
                <div class="protocol-card">
                    <h4>Nguyên tắc ${idx + 1}</h4>
                    <p>${p}</p>
                </div>
            `;
        });
        html += `</div>`;
    } else if (secKey === 'sec-3') {
        const m3 = protocolsData.muc_3;
        html += `<div class="protocol-section"><h3>${m3.title}</h3>`;
        m3.cases.forEach(c => {
            html += `
                <div class="protocol-card">
                    <h4>Trạng thái: ${c.status}</h4>
                    <p><strong>Định nghĩa:</strong> ${c.definition}</p>
                    <p><strong>Quy trình xử lý:</strong> ${c.protocol}</p>
                    ${c.steps ? `<ul style="margin-left:20px; margin-top:6px; color:#E2E8F0;">${c.steps.map(st => `<li>${st}</li>`).join('')}</ul>` : ''}
                </div>
            `;
        });
        html += `</div>`;
    } else if (secKey === 'sec-4') {
        const m4 = protocolsData.muc_4;
        html += `<div class="protocol-section"><h3>${m4.title}</h3>`;
        m4.guidelines.forEach((g, idx) => {
            html += `
                <div class="protocol-card">
                    <h4>Quy định ${idx + 1}</h4>
                    <p>${g}</p>
                </div>
            `;
        });
        html += `</div>`;
    } else if (secKey === 'sec-5') {
        const m5 = protocolsData.muc_5;
        html += `<div class="protocol-section"><h3>${m5.title}</h3>`;
        html += `
            <div class="table-responsive">
                <table class="risk-table">
                    <thead>
                        <tr>
                            <th>Mã</th>
                            <th>Hạng Mục</th>
                            <th>Rủi Ro Nhận Diện</th>
                            <th>Xác Suất</th>
                            <th>Mức Độ</th>
                            <th>Biện Pháp Phòng Ngừa</th>
                            <th>Phương Án Ứng Phó Khẩn Cấp</th>
                        </tr>
                    </thead>
                    <tbody>
        `;
        m5.risks.forEach(r => {
            html += `
                <tr>
                    <td><strong>${r.id}</strong></td>
                    <td><span class="shift-id-tag">${r.category}</span></td>
                    <td>${r.risk_event}</td>
                    <td><span style="color:#FBBF24">${r.probability}</span></td>
                    <td><span style="color:#F87171; font-weight:700">${r.impact}</span></td>
                    <td>${r.prevention}</td>
                    <td>${r.mitigation}</td>
                </tr>
            `;
        });
        html += `</tbody></table></div></div>`;
    }

    body.innerHTML = html;
}
