// Client-side Application Controller for Hùng Vương Concert Scheduler

document.addEventListener('DOMContentLoaded', () => {
    initTabs();
    initModals();
    initEventListeners();
    loadCurrentSchedule();
    loadCaNgoaiList();
    loadHeatmapData();
    loadIncidentLogs();
    loadProtocols();
});

let globalScheduleData = null;
let globalShifts = [];
let globalMembers = [];
let globalCaNgoai = [];
let globalPreviewData = null;
let currentEditingShift = null;

// Tab Switching
function initTabs() {
    const navItems = document.querySelectorAll('.nav-item');
    const tabContents = document.querySelectorAll('.tab-content');
    const pageTitle = document.getElementById('pageTitle');

    const titles = {
        'tab-schedule': 'Lịch Trực Toàn Bộ Các Ngày Trong Tuần',
        'tab-optimizer': 'Tinh Chỉnh Tham Số & Tối Ưu Hóa (OR-Tools)',
        'tab-ca-ngoai': 'Quản Lý & Phân Bổ Ca Bán Ngoài',
        'tab-analytics': 'Báo Cáo Thống Kê & Heatmap Thời Gian Rảnh',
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

function initModals() {
    // Shift Edit Modal
    const shiftModal = document.getElementById('shiftEditModal');
    document.getElementById('btnCloseShiftModal')?.addEventListener('click', () => shiftModal.classList.remove('active'));
    document.getElementById('btnCancelShiftEdit')?.addEventListener('click', () => shiftModal.classList.remove('active'));

    // Upload Data Modal
    const uploadModal = document.getElementById('uploadDataModal');
    document.getElementById('btnOpenUploadModal')?.addEventListener('click', () => uploadModal.classList.add('active'));
    document.getElementById('btnCloseUploadModal')?.addEventListener('click', () => uploadModal.classList.remove('active'));

    // Preview Modal
    const previewModal = document.getElementById('previewModal');
    document.getElementById('btnOpenPreviewModal')?.addEventListener('click', openPreviewModal);
    document.getElementById('btnClosePreviewModal')?.addEventListener('click', () => previewModal.classList.remove('active'));
}

function initEventListeners() {
    // Quick optimize button
    document.getElementById('btnQuickOptimize')?.addEventListener('click', () => {
        runOptimizerWithParams({});
    });

    // Optimizer Form
    document.getElementById('optimizerForm')?.addEventListener('submit', (e) => {
        e.preventDefault();
        const phongChinh = document.getElementById('cfgPhongChinh').value;
        const phongDP = document.getElementById('cfgPhongDP').value;
        const minShifts = document.getElementById('cfgMinShifts').value;
        const maxShifts = document.getElementById('cfgMaxShifts').value;
        const maxDaily = document.getElementById('cfgMaxDaily').value;
        const enableNgoai = document.getElementById('chkEnableNgoai').checked;

        runOptimizerWithParams({
            phong_chinh_count: phongChinh,
            phong_dp_count: phongDP,
            min_shifts: minShifts,
            max_shifts: maxShifts,
            max_shifts_per_day: maxDaily,
            enable_ca_ngoai: enableNgoai,
            custom_ca_ngoai: globalCaNgoai
        });
    });

    // Ca Ngoài Preset Dropdown
    document.getElementById('selectNgoaiPreset')?.addEventListener('change', (e) => {
        const val = e.target.value;
        if (val !== 'custom') {
            const parts = val.split('-');
            document.getElementById('inputNgoaiStart').value = parts[0];
            document.getElementById('inputNgoaiEnd').value = parts[1];
        }
    });

    // Add Ca Ngoài Form
    document.getElementById('formAddCaNgoai')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const name = document.getElementById('inputNgoaiName').value.trim();
        const day = document.getElementById('selectNgoaiDay').value;
        const startT = document.getElementById('inputNgoaiStart').value.trim();
        const endT = document.getElementById('inputNgoaiEnd').value.trim();
        const chinh = parseInt(document.getElementById('selectNgoaiChinh').value);
        const dp = parseInt(document.getElementById('selectNgoaiDP').value);

        if (!name) return;

        const newItem = {
            name: name,
            day: day,
            start_time: startT,
            end_time: endT,
            chinh: chinh,
            dp: dp
        };

        const res = await fetch('/api/ca-ngoai', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'add', item: newItem })
        });
        const data = await res.json();
        if (data.success) {
            globalCaNgoai = data.list;
            renderCaNgoaiTable();
            document.getElementById('inputNgoaiName').value = '';
        }
    });

    // Clear all Ca Ngoài
    document.getElementById('btnClearAllCaNgoai')?.addEventListener('click', async () => {
        if (confirm('Bạn có chắc chắn muốn xóa tất cả ca bán ngoài?')) {
            const res = await fetch('/api/ca-ngoai', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ action: 'clear' })
            });
            const data = await res.json();
            if (data.success) {
                globalCaNgoai = [];
                renderCaNgoaiTable();
            }
        }
    });

    // Master Toggle Ca Ngoài
    document.getElementById('chkMasterNgoai')?.addEventListener('change', async (e) => {
        const enabled = e.target.checked;
        document.getElementById('chkEnableNgoai').checked = enabled;
        await fetch('/api/ca-ngoai', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ enabled: enabled })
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

    // Upload & Sync Data
    document.getElementById('btnSyncGoogleSheet')?.addEventListener('click', handleSyncGoogleSheet);
    document.getElementById('btnUploadFile')?.addEventListener('click', handleUploadFile);

    // Shift Edit Save
    document.getElementById('btnSaveShiftEdit')?.addEventListener('click', handleSaveShiftEdit);

    // Incident Shift Select Change
    document.getElementById('incidentShiftSelect')?.addEventListener('change', handleIncidentShiftChange);
    document.getElementById('btnSubmitIncident')?.addEventListener('click', handleSubmitIncident);

    // Preview Sheet Tabs
    document.querySelectorAll('.p-tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.p-tab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            renderPreviewSheet(btn.getAttribute('data-sheet'));
        });
    });

    // Copy for Google Sheets
    document.getElementById('btnCopyForGSheets')?.addEventListener('click', copyCurrentPreviewTable);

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

// Load Ca Ngoài List
async function loadCaNgoaiList() {
    try {
        const res = await fetch('/api/ca-ngoai');
        const data = await res.json();
        if (data.success) {
            globalCaNgoai = data.list || [];
            document.getElementById('chkMasterNgoai').checked = data.enabled;
            document.getElementById('chkEnableNgoai').checked = data.enabled;
            renderCaNgoaiTable();
        }
    } catch (e) {
        console.error('Error loading ca ngoai:', e);
    }
}

// Render Ca Ngoài Table
function renderCaNgoaiTable() {
    const tbody = document.getElementById('caNgoaiTableBody');
    if (!tbody) return;

    if (!globalCaNgoai.length) {
        tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; color:var(--text-muted); padding:20px;">Chưa có ca bán ngoài nào. Vui lòng thêm từ bảng bên trái.</td></tr>`;
        return;
    }

    let html = '';
    globalCaNgoai.forEach((item, idx) => {
        html += `
            <tr>
                <td style="text-align:center; font-weight:700;">${idx + 1}</td>
                <td><strong>${item.name}</strong></td>
                <td style="text-align:center;">${item.day}</td>
                <td style="text-align:center;">${item.start_time}</td>
                <td style="text-align:center;">${item.end_time}</td>
                <td style="text-align:center; color:#60A5FA; font-weight:700;">${item.chinh}</td>
                <td style="text-align:center; color:#C084FC; font-weight:700;">${item.dp}</td>
                <td style="text-align:center;">
                    <button class="btn-delete-row" onclick="deleteCaNgoaiItem('${item.id}')">
                        <i class="fa-solid fa-trash-can"></i> Xóa
                    </button>
                </td>
            </tr>
        `;
    });
    tbody.innerHTML = html;
}

window.deleteCaNgoaiItem = async function(id) {
    const res = await fetch('/api/ca-ngoai', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'delete', id: id })
    });
    const data = await res.json();
    if (data.success) {
        globalCaNgoai = data.list;
        renderCaNgoaiTable();
    }
};

// Run Optimizer API
async function runOptimizerWithParams(params) {
    const btn = document.getElementById('btnRunOptimizer');
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-circle-notch fa-spin"></i> Đang giải bài toán tối ưu với OR-Tools...';
    }

    try {
        const payload = {
            ...params,
            custom_ca_ngoai: globalCaNgoai
        };
        const res = await fetch('/api/schedule/run', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (data.success) {
            globalScheduleData = data.result;
            populateUI();
            alert('🎉 Tối ưu hóa lịch trực thành công! Đã tự động phân rõ Trực chính & Dự phòng.');
        } else {
            alert('❌ Lỗi: ' + (data.message || 'Không thể giải bài toán'));
        }
    } catch (e) {
        alert('Lỗi kết nối server: ' + e.message);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = '<i class="fa-solid fa-play"></i> Thực Thi Thuật Toán Phân Ca Tối Ưu (Google OR-Tools CP-SAT)';
        }
    }
}

function populateUI() {
    if (!globalScheduleData) return;

    renderScheduleCards();
    renderKPIs();
    renderMemberTable();
    renderAuditResults();
    loadHeatmapData();
    populateIncidentShiftDropdown();
}

// Render Schedule Cards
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

            const isLeader = s.shift_leader === m.name;
            const roleClass = m.role === 'Chính' ? 'chinh' : 'dp';
            const roleLabel = m.role === 'Chính' ? 'Trực chính' : 'Dự phòng';

            membersHtml += `
                <div class="member-chip ${isLeader ? 'leader' : ''}">
                    <span class="member-name">
                        <i class="fa-solid fa-user"></i> ${m.name}
                        <span class="role-badge ${roleClass}">${roleLabel}</span>
                    </span>
                    <span class="member-dept-tag ${deptClass}">${m.department.replace('Ban ', '')}</span>
                </div>
            `;
        });

        const chinhCount = s.assigned_members.filter(m => m.role === 'Chính').length;
        const dpCount = s.assigned_members.filter(m => m.role !== 'Chính').length;

        html += `
            <div class="shift-card ${typeClass}" onclick="openShiftEditModal('${s.shift_id}')">
                <div class="shift-card-header">
                    <span class="shift-id-tag">${s.shift_id}</span>
                    <span class="shift-badge ${typeClass}">${typeBadge}</span>
                </div>
                <div class="shift-time-box">
                    <i class="fa-solid fa-clock"></i> ${s.day} (${s.date || 'Tuần F&B'}) | ${s.slot}
                </div>
                <div class="shift-location">
                    <i class="fa-solid fa-location-dot"></i> ${s.location}
                </div>
                <div style="font-size:12px; margin-bottom:10px;">
                    Trưởng ca: <span class="shift-leader-tag">${s.shift_leader || 'Chưa chỉ định'}</span>
                </div>
                <div class="shift-members-list">
                    <div style="display:flex; justify-content:space-between; font-size:11.5px; color:var(--text-muted); margin-bottom:4px;">
                        <span>Phân bổ: <strong>${chinhCount} Chính + ${dpCount} DP</strong></span>
                        <span style="color:${s.is_filled ? '#34D399':'#F87171'}">${s.is_filled ? '✓ Đủ định mức' : '! Thiếu'}</span>
                    </div>
                    ${membersHtml}
                </div>
                <div class="shift-card-action">
                    <button class="btn-card-edit"><i class="fa-solid fa-pen-to-square"></i> Chỉnh sửa ca này</button>
                </div>
            </div>
        `;
    });

    container.innerHTML = html;
}

// Open Shift Edit Modal
window.openShiftEditModal = function(shiftId) {
    if (!globalScheduleData) return;
    const s = globalScheduleData.assigned_shifts.find(item => item.shift_id === shiftId);
    if (!s) return;

    currentEditingShift = s;
    const modal = document.getElementById('shiftEditModal');
    document.getElementById('modalShiftTitle').innerHTML = `<i class="fa-solid fa-pen-to-square"></i> Chỉnh Sửa Ca ${s.shift_id} (${s.day} - ${s.slot})`;

    let leaderOptions = '';
    s.assigned_members.forEach(m => {
        const sel = s.shift_leader === m.name ? 'selected' : '';
        leaderOptions += `<option value="${m.name}" ${sel}>${m.name} (${m.department} - ${m.role})</option>`;
    });

    let membersListHtml = '';
    s.assigned_members.forEach((m, idx) => {
        membersListHtml += `
            <div class="member-edit-row" style="display:flex; align-items:center; justify-content:space-between; background:rgba(30,41,59,0.5); padding:10px 14px; border-radius:6px; margin-bottom:8px; border:1px solid var(--border-color);">
                <div>
                    <strong>${m.name}</strong> - <span>${m.department}</span> (SĐT: ${m.phone})
                    <div style="font-size:11px; color:var(--text-muted)">Phương tiện: ${m.vehicle || 'Không'} &bull; ${m.job}</div>
                </div>
                <div style="display:flex; align-items:center; gap:8px;">
                    <select class="custom-select member-role-select" data-member-id="${m.member_id}" style="width:110px; padding:4px 8px; font-size:12px;">
                        <option value="Chính" ${m.role === 'Chính' ? 'selected' : ''}>Trực chính</option>
                        <option value="Dự phòng" ${m.role !== 'Chính' ? 'selected' : ''}>Dự phòng</option>
                    </select>
                </div>
            </div>
        `;
    });

    const bodyHtml = `
        <div class="form-group" style="margin-bottom:16px;">
            <label><strong>Chỉ định Trưởng ca (Ca trưởng):</strong></label>
            <select id="modalSelectLeader" class="custom-select">${leaderOptions}</select>
        </div>
        <div class="form-group">
            <label><strong>Danh sách nhân sự trong ca (${s.assigned_count} người):</strong></label>
            <div style="margin-top:8px;">
                ${membersListHtml}
            </div>
        </div>
    `;

    document.getElementById('modalShiftBody').innerHTML = bodyHtml;
    modal.classList.add('active');
};

async function handleSaveShiftEdit() {
    if (!currentEditingShift) return;

    const newLeader = document.getElementById('modalSelectLeader')?.value;
    const memberUpdates = [];

    document.querySelectorAll('.member-role-select').forEach(sel => {
        memberUpdates.push({
            member_id: sel.getAttribute('data-member-id'),
            role: sel.value
        });
    });

    try {
        const res = await fetch('/api/shift/update', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                shift_id: currentEditingShift.shift_id,
                shift_leader: newLeader,
                assigned_members: memberUpdates
            })
        });
        const data = await res.json();
        if (data.success) {
            // Update in local data
            const idx = globalScheduleData.assigned_shifts.findIndex(s => s.shift_id === currentEditingShift.shift_id);
            if (idx !== -1) globalScheduleData.assigned_shifts[idx] = data.shift;

            renderScheduleCards();
            document.getElementById('shiftEditModal').classList.remove('active');
            alert('✓ Đã cập nhật Trưởng ca và thông tin nhân sự thành công!');
        }
    } catch (e) {
        alert('Lỗi cập nhật: ' + e.message);
    }
}

// Heatmap Data Loading & Rendering
async function loadHeatmapData() {
    try {
        const res = await fetch('/api/heatmap');
        const data = await res.json();
        if (data.success) {
            renderHeatmapTable(data.heatmap);
        }
    } catch (e) {
        console.error('Error loading heatmap:', e);
    }
}

function renderHeatmapTable(heatmapData) {
    const container = document.getElementById('heatmapContainer');
    if (!container || !heatmapData) return;

    const slots = heatmapData.slots;
    const matrix = heatmapData.matrix;

    let tableHtml = `
        <table class="heatmap-table">
            <thead>
                <tr>
                    <th style="width:120px;">Thứ / Khung Giờ</th>
                    ${slots.map(s => `<th>${s}</th>`).join('')}
                </tr>
            </thead>
            <tbody>
    `;

    matrix.forEach(row => {
        tableHtml += `<tr><td style="font-weight:700; background:rgba(30,41,59,0.8);">${row.day}</td>`;
        row.slots.forEach(cell => {
            const memberNames = cell.free_members.slice(0, 10).map(m => m.name).join(', ') + (cell.free_members.length > 10 ? '...' : '');
            tableHtml += `
                <td class="lvl-${cell.level}" title="${row.day} (${cell.slot}): ${cell.count} thành viên rảnh\n${memberNames}">
                    <div class="heat-cell-val">${cell.count}</div>
                    <div class="heat-cell-pct">${cell.percentage}% TV rảnh</div>
                </td>
            `;
        });
        tableHtml += `</tr>`;
    });

    tableHtml += `</tbody></table>`;
    container.innerHTML = tableHtml;
}

// KPI Rendering
function renderKPIs() {
    const summary = globalScheduleData.summary || {};
    const audit = globalScheduleData.audit_results || {};

    document.getElementById('kpiTotalMembers').textContent = summary.total_members || 50;
    document.getElementById('kpiTotalShifts').textContent = summary.total_active_shifts || 70;
    document.getElementById('kpiAvgShifts').textContent = (summary.avg_shifts_per_member || 3.9).toFixed(1);
    document.getElementById('kpiFairness').textContent = `${audit.fairness_metrics?.fairness_score || 97}%`;
}

// Member Workload Table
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

// Audit Results Rendering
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

// Incident Management & Live Suggestion
function populateIncidentShiftDropdown() {
    const sel = document.getElementById('incidentShiftSelect');
    if (!sel || !globalScheduleData) return;

    let opts = '<option value="">-- Chọn ca trực phát sinh sự cố --</option>';
    globalScheduleData.assigned_shifts.forEach(s => {
        opts += `<option value="${s.shift_id}">${s.shift_id} - ${s.day} ${s.slot} (${s.type_label})</option>`;
    });
    sel.innerHTML = opts;
}

async function handleIncidentShiftChange() {
    const shiftId = document.getElementById('incidentShiftSelect')?.value;
    const absentSel = document.getElementById('incidentAbsentSelect');
    const repSel = document.getElementById('incidentReplacementSelect');
    const hint = document.getElementById('replacementHint');

    if (!shiftId || !globalScheduleData) {
        if (absentSel) absentSel.innerHTML = '<option value="">-- Chọn thành viên --</option>';
        if (repSel) repSel.innerHTML = '<option value="">-- Chọn nhân sự thay thế --</option>';
        return;
    }

    const s = globalScheduleData.assigned_shifts.find(item => item.shift_id === shiftId);
    if (!s) return;

    // Populate currently assigned members for absent choice
    let absentOpts = '<option value="">-- Chọn người vắng / đi trễ --</option>';
    s.assigned_members.forEach(m => {
        absentOpts += `<option value="${m.member_id}">${m.name} (${m.role} - ${m.department})</option>`;
    });
    if (absentSel) absentSel.innerHTML = absentOpts;

    // Fetch smart suggested backups who are actually free
    try {
        if (hint) hint.textContent = 'Đang tra cứu nhân sự rảnh...';
        const res = await fetch(`/api/contingency/suggest?shift_id=${shiftId}`);
        const data = await res.json();
        if (data.success) {
            let repOpts = '<option value="">-- Chọn nhân sự thay thế --</option>';
            data.candidates.forEach(c => {
                const star = c.is_standby ? '⚡ [Đội ứng biến] ' : '';
                repOpts += `<option value="${c.member_id}">${star}${c.name} - ${c.department} (SĐT: ${c.phone})</option>`;
            });
            if (repSel) repSel.innerHTML = repOpts;
            if (hint) hint.textContent = `Tìm thấy ${data.total} thành viên rảnh vào khung giờ này (Đội ứng biến được ưu tiên đầu danh sách)`;
        }
    } catch (e) {
        if (hint) hint.textContent = 'Lỗi tra cứu nhân sự: ' + e.message;
    }
}

async function handleSubmitIncident() {
    const shiftId = document.getElementById('incidentShiftSelect')?.value;
    const absentId = document.getElementById('incidentAbsentSelect')?.value;
    const repId = document.getElementById('incidentReplacementSelect')?.value;
    const statusType = document.getElementById('incidentStatusSelect')?.value;
    const note = document.getElementById('incidentNote')?.value;
    const msg = document.getElementById('incidentResultMsg');

    if (!shiftId) {
        if (msg) {
            msg.className = 'swap-msg error';
            msg.textContent = 'Vui lòng chọn ca trực!';
        }
        return;
    }

    try {
        const res = await fetch('/api/contingency/log-incident', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                shift_id: shiftId,
                absent_member_id: absentId,
                replacement_member_id: repId,
                status_type: statusType,
                note: note
            })
        });
        const data = await res.json();
        if (data.success) {
            if (msg) {
                msg.className = 'swap-msg success';
                msg.textContent = data.message;
            }
            loadIncidentLogs();
            loadCurrentSchedule();
        } else {
            if (msg) {
                msg.className = 'swap-msg error';
                msg.textContent = data.message;
            }
        }
    } catch (e) {
        if (msg) {
            msg.className = 'swap-msg error';
            msg.textContent = 'Lỗi: ' + e.message;
        }
    }
}

async function loadIncidentLogs() {
    try {
        const res = await fetch('/api/contingency/incidents');
        const data = await res.json();
        if (data.success) {
            renderIncidentLogs(data.incidents);
        }
    } catch (e) {
        console.error('Error loading incidents:', e);
    }
}

function renderIncidentLogs(incidents) {
    const container = document.getElementById('incidentLogsList');
    if (!container) return;

    if (!incidents || !incidents.length) {
        container.innerHTML = `<div style="color:var(--text-muted); font-size:12.5px; text-align:center; padding:30px;">Chưa có sự cố điểm danh nào được ghi nhận.</div>`;
        return;
    }

    let html = '';
    incidents.forEach(inc => {
        html += `
            <div class="incident-card">
                <div class="incident-card-top">
                    <span>${inc.shift_id} (${inc.day} ${inc.slot})</span>
                    <span style="color:#FBBF24;">${inc.status_type}</span>
                </div>
                <div><strong>Người vắng/trễ:</strong> ${inc.absent_member} &bull; <strong>Thay thế:</strong> <span style="color:#34D399;">${inc.replacement_member}</span></div>
                <div style="font-size:11px; color:var(--text-muted); margin-top:4px;">Ghi chú: ${inc.note || 'Không có'} &bull; Thời gian: ${inc.timestamp}</div>
            </div>
        `;
    });
    container.innerHTML = html;
}

// Data Upload & Google Sheet Sync
async function handleSyncGoogleSheet() {
    const url = document.getElementById('inputGoogleSheetUrl')?.value.trim();
    const msg = document.getElementById('uploadStatusMsg');
    if (!url) {
        if (msg) {
            msg.className = 'swap-msg error';
            msg.textContent = 'Vui lòng nhập link Google Sheet!';
        }
        return;
    }

    if (msg) {
        msg.className = 'swap-msg';
        msg.style.display = 'block';
        msg.textContent = 'Đang đồng bộ dữ liệu từ Google Sheets...';
    }

    try {
        const res = await fetch('/api/upload-data', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ google_sheet_url: url })
        });
        const data = await res.json();
        if (data.success) {
            if (msg) {
                msg.className = 'swap-msg success';
                msg.textContent = data.message;
            }
            setTimeout(() => {
                document.getElementById('uploadDataModal').classList.remove('active');
                loadCurrentSchedule();
            }, 1500);
        } else {
            if (msg) {
                msg.className = 'swap-msg error';
                msg.textContent = data.message;
            }
        }
    } catch (e) {
        if (msg) {
            msg.className = 'swap-msg error';
            msg.textContent = 'Lỗi kết nối Google Sheets: ' + e.message;
        }
    }
}

async function handleUploadFile() {
    const fileInput = document.getElementById('inputFileUpload');
    const msg = document.getElementById('uploadStatusMsg');
    if (!fileInput.files.length) {
        if (msg) {
            msg.className = 'swap-msg error';
            msg.textContent = 'Vui lòng chọn file Excel hoặc CSV!';
        }
        return;
    }

    const formData = new FormData();
    formData.append('file', fileInput.files[0]);

    if (msg) {
        msg.className = 'swap-msg';
        msg.style.display = 'block';
        msg.textContent = 'Đang tải lên và xử lý dữ liệu...';
    }

    try {
        const res = await fetch('/api/upload-data', {
            method: 'POST',
            body: formData
        });
        const data = await res.json();
        if (data.success) {
            if (msg) {
                msg.className = 'swap-msg success';
                msg.textContent = data.message;
            }
            setTimeout(() => {
                document.getElementById('uploadDataModal').classList.remove('active');
                loadCurrentSchedule();
            }, 1500);
        } else {
            if (msg) {
                msg.className = 'swap-msg error';
                msg.textContent = data.message;
            }
        }
    } catch (e) {
        if (msg) {
            msg.className = 'swap-msg error';
            msg.textContent = 'Lỗi tải lên: ' + e.message;
        }
    }
}

// Preview Modal & Google Sheets Copy
async function openPreviewModal() {
    const modal = document.getElementById('previewModal');
    modal.classList.add('active');

    try {
        const res = await fetch('/api/preview');
        const data = await res.json();
        if (data.success) {
            globalPreviewData = data.preview;
            renderPreviewSheet('tong_ca_truc');
        }
    } catch (e) {
        console.error('Error loading preview:', e);
    }
}

let currentPreviewSheetKey = 'tong_ca_truc';
function renderPreviewSheet(sheetKey) {
    currentPreviewSheetKey = sheetKey;
    const container = document.getElementById('previewTableWrap');
    if (!container || !globalPreviewData || !globalPreviewData[sheetKey]) return;

    const sheet = globalPreviewData[sheetKey];
    let html = `
        <table class="data-table" id="currentPreviewTable">
            <thead>
                <tr>${sheet.headers.map(h => `<th>${h}</th>`).join('')}</tr>
            </thead>
            <tbody>
                ${sheet.rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}
            </tbody>
        </table>
    `;
    container.innerHTML = html;
}

function copyCurrentPreviewTable() {
    if (!globalPreviewData || !globalPreviewData[currentPreviewSheetKey]) return;
    const sheet = globalPreviewData[currentPreviewSheetKey];

    let tsv = sheet.headers.join('\t') + '\n';
    sheet.rows.forEach(r => {
        tsv += r.join('\t') + '\n';
    });

    navigator.clipboard.writeText(tsv).then(() => {
        alert(`✓ Đã sao chép dữ liệu sheet '${currentPreviewSheetKey}' vào Clipboard!\nBạn có thể mở Google Sheets và dán (Ctrl+V) trực tiếp.`);
    }).catch(err => {
        alert('Không thể sao chép: ' + err);
    });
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
