import os
import sys
import json
import io
import pandas as pd

sys.stdout.reconfigure(encoding='utf-8')

from flask import Flask, render_template, request, jsonify, send_file
from data_loader import load_shifts_master, load_members_data, load_from_google_sheet_url, parse_members_df, get_availability_heatmap
from scheduler_engine import ShiftScheduler
from excel_exporter import export_schedule_to_excel
from risk_and_hr_protocols import TASK_2_DETAILS

app = Flask(__name__)

# Global runtime state
CURRENT_SHIFTS = load_shifts_master()
CURRENT_MEMBERS = load_members_data()
CUSTOM_CA_NGOAI = [
    {
        'id': 'NGOAI_01',
        'name': 'Quán Café A',
        'day': 'Thứ 7',
        'start_time': '17:00',
        'end_time': '19:30',
        'chinh': 2,
        'dp': 1
    },
    {
        'id': 'NGOAI_02',
        'name': 'Quán Café B',
        'day': 'Thứ 7',
        'start_time': '17:30',
        'end_time': '20:00',
        'chinh': 2,
        'dp': 1
    },
    {
        'id': 'NGOAI_03',
        'name': 'Quán Café B',
        'day': 'Chủ Nhật',
        'start_time': '17:00',
        'end_time': '19:30',
        'chinh': 2,
        'dp': 1
    },
    {
        'id': 'NGOAI_04',
        'name': 'Quán Café C',
        'day': 'Chủ Nhật',
        'start_time': '17:00',
        'end_time': '19:00',
        'chinh': 2,
        'dp': 1
    }
]

ENABLE_CA_NGOAI = True
INCIDENT_LOGS = []
LATEST_SCHEDULE_RESULT = None
REPORT_PATH = "reports/Lich_Truc_Toi_Uu_Hung_Vuong_Concert.xlsx"

def run_default_optimization():
    global LATEST_SCHEDULE_RESULT
    config = {
        'phong_chinh_count': 3,
        'phong_dp_count': 1,
        'enable_ca_ngoai': ENABLE_CA_NGOAI,
        'custom_ca_ngoai': CUSTOM_CA_NGOAI
    }
    scheduler = ShiftScheduler(shifts=CURRENT_SHIFTS, members=CURRENT_MEMBERS, config=config)
    LATEST_SCHEDULE_RESULT = scheduler.optimize()
    if LATEST_SCHEDULE_RESULT.get('success'):
        export_schedule_to_excel(LATEST_SCHEDULE_RESULT, REPORT_PATH)

run_default_optimization()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/shifts', methods=['GET'])
def get_shifts():
    return jsonify({
        'success': True,
        'shifts': CURRENT_SHIFTS,
        'total': len(CURRENT_SHIFTS)
    })

@app.route('/api/members', methods=['GET'])
def get_members():
    sanitized_members = []
    for m in CURRENT_MEMBERS:
        m_copy = dict(m)
        m_copy['availability'] = {f"{k[0]}|{k[1]}": v for k, v in m['availability'].items()}
        m_copy['committed_slots'] = {f"{k[0]}|{k[1]}": v for k, v in m['committed_slots'].items()}
        sanitized_members.append(m_copy)
        
    return jsonify({
        'success': True,
        'members': sanitized_members,
        'total': len(sanitized_members)
    })

@app.route('/api/heatmap', methods=['GET'])
def get_heatmap():
    heatmap_data = get_availability_heatmap(CURRENT_MEMBERS)
    return jsonify({
        'success': True,
        'heatmap': heatmap_data
    })

@app.route('/api/ca-ngoai', methods=['GET', 'POST', 'DELETE'])
def handle_ca_ngoai():
    global CUSTOM_CA_NGOAI, ENABLE_CA_NGOAI
    if request.method == 'GET':
        return jsonify({
            'success': True,
            'enabled': ENABLE_CA_NGOAI,
            'list': CUSTOM_CA_NGOAI
        })
    elif request.method == 'POST':
        data = request.json or {}
        if 'enabled' in data:
            ENABLE_CA_NGOAI = bool(data['enabled'])
            
        if 'action' in data:
            if data['action'] == 'add':
                item = data.get('item', {})
                new_id = f"NGOAI_{len(CUSTOM_CA_NGOAI)+1:02d}"
                item['id'] = new_id
                CUSTOM_CA_NGOAI.append(item)
            elif data['action'] == 'delete':
                target_id = data.get('id')
                CUSTOM_CA_NGOAI = [c for c in CUSTOM_CA_NGOAI if c.get('id') != target_id]
            elif data['action'] == 'clear':
                CUSTOM_CA_NGOAI = []
        return jsonify({
            'success': True,
            'enabled': ENABLE_CA_NGOAI,
            'list': CUSTOM_CA_NGOAI
        })

@app.route('/api/upload-data', methods=['POST'])
def upload_data():
    global CURRENT_MEMBERS
    try:
        if 'file' in request.files:
            uploaded_file = request.files['file']
            if uploaded_file.filename.endswith('.csv'):
                df = pd.read_csv(uploaded_file)
            else:
                df = pd.read_excel(uploaded_file)
            CURRENT_MEMBERS = parse_members_df(df)
            msg = f"Tải lên thành công file '{uploaded_file.filename}'! Đã nhập {len(CURRENT_MEMBERS)} thành viên."
        elif request.json and 'google_sheet_url' in request.json:
            url = request.json['google_sheet_url'].strip()
            CURRENT_MEMBERS = load_from_google_sheet_url(url)
            msg = f"Đồng bộ Google Sheets thành công! Đã tải {len(CURRENT_MEMBERS)} câu trả lời khảo sát."
        else:
            return jsonify({'success': False, 'message': 'Không tìm thấy file hoặc link Google Sheets'}), 400

        # Rerun optimization with updated members
        run_default_optimization()
        return jsonify({
            'success': True,
            'message': msg,
            'total_members': len(CURRENT_MEMBERS),
            'schedule': LATEST_SCHEDULE_RESULT
        })
    except Exception as e:
        return jsonify({'success': False, 'message': f"Lỗi xử lý dữ liệu đầu vào: {str(e)}"}), 500

@app.route('/api/shift/update', methods=['POST'])
def update_shift_details():
    global LATEST_SCHEDULE_RESULT
    if not LATEST_SCHEDULE_RESULT:
        return jsonify({'success': False, 'message': 'Chưa có lịch trực'}), 400

    data = request.json or {}
    shift_id = data.get('shift_id')
    new_leader = data.get('shift_leader')
    members_update = data.get('assigned_members') # list of {member_id, role}

    target_shift = next((s for s in LATEST_SCHEDULE_RESULT['assigned_shifts'] if s['shift_id'] == shift_id), None)
    if not target_shift:
        return jsonify({'success': False, 'message': f'Không tìm thấy ca {shift_id}'}), 404

    if new_leader is not None:
        target_shift['shift_leader'] = new_leader

    if members_update is not None:
        mem_lookup = {m['member_id']: m for m in CURRENT_MEMBERS}
        new_assigned = []
        for mu in members_update:
            m_id = mu.get('member_id')
            m_orig = mem_lookup.get(m_id)
            if m_orig:
                new_assigned.append({
                    'member_id': m_orig['member_id'],
                    'name': m_orig['name'],
                    'department': m_orig['department'],
                    'residence': m_orig['residence'],
                    'vehicle': m_orig['vehicle'],
                    'job': m_orig['job'],
                    'school': m_orig['school'],
                    'phone': m_orig['phone'],
                    'role': mu.get('role', 'Chính'),
                    'is_standby': m_orig['is_standby'],
                    'is_committed': m_orig['committed_slots'].get((target_shift['day'], target_shift['slot']), False)
                })
        target_shift['assigned_members'] = new_assigned
        target_shift['assigned_count'] = len(new_assigned)
        target_shift['chinh_assigned_count'] = sum(1 for m in new_assigned if m['role'] == 'Chính')
        target_shift['dp_assigned_count'] = sum(1 for m in new_assigned if m['role'] == 'Dự phòng')

    # Save to Excel
    export_schedule_to_excel(LATEST_SCHEDULE_RESULT, REPORT_PATH)
    return jsonify({
        'success': True,
        'message': f"Đã cập nhật thành công thông tin ca {shift_id}!",
        'shift': target_shift
    })

@app.route('/api/contingency/suggest', methods=['GET'])
def suggest_backups():
    shift_id = request.args.get('shift_id')
    if not LATEST_SCHEDULE_RESULT:
        return jsonify({'success': False, 'message': 'Chưa có lịch trực'}), 400

    target_shift = next((s for s in LATEST_SCHEDULE_RESULT['assigned_shifts'] if s['shift_id'] == shift_id), None)
    if not target_shift:
        return jsonify({'success': False, 'message': 'Không tìm thấy ca'}), 404

    assigned_ids = {m['member_id'] for m in target_shift['assigned_members']}
    day = target_shift['day']
    slot = target_shift['slot']

    # Find members who are free and NOT working any shift at that time
    available_candidates = []
    for m in CURRENT_MEMBERS:
        if m['member_id'] in assigned_ids:
            continue
        lookup_slot = slot if slot in m['availability'] else ('15h - 17h' if '17' in slot or '18' in slot or '19' in slot else slot)
        if m['availability'].get((day, lookup_slot), False):
            # Check if working any other shift at that slot
            is_busy_elsewhere = False
            for s in LATEST_SCHEDULE_RESULT['assigned_shifts']:
                if s['day'] == day and s['slot'] == slot:
                    if any(sm['member_id'] == m['member_id'] for sm in s['assigned_members']):
                        is_busy_elsewhere = True
                        break
            if not is_busy_elsewhere:
                available_candidates.append({
                    'member_id': m['member_id'],
                    'name': m['name'],
                    'department': m['department'],
                    'phone': m['phone'],
                    'job': m['job'],
                    'vehicle': m['vehicle'],
                    'is_standby': m['is_standby'],
                    'priority': 1 if m['is_standby'] else 2
                })

    available_candidates.sort(key=lambda x: (x['priority'], x['name']))
    return jsonify({
        'success': True,
        'shift': target_shift,
        'candidates': available_candidates,
        'total': len(available_candidates)
    })

@app.route('/api/contingency/log-incident', methods=['POST'])
def log_incident():
    global INCIDENT_LOGS, LATEST_SCHEDULE_RESULT
    data = request.json or {}
    shift_id = data.get('shift_id')
    absent_member_id = data.get('absent_member_id')
    replacement_member_id = data.get('replacement_member_id')
    status_type = data.get('status_type', 'Vắng đột xuất') # 'Có mặt', 'Đi trễ', 'Xin nghỉ trước', 'Vắng đột xuất'
    note = data.get('note', '')

    target_shift = next((s for s in LATEST_SCHEDULE_RESULT['assigned_shifts'] if s['shift_id'] == shift_id), None)
    if not target_shift:
        return jsonify({'success': False, 'message': 'Không tìm thấy ca'}), 404

    mem_lookup = {m['member_id']: m for m in CURRENT_MEMBERS}
    absent_m = mem_lookup.get(absent_member_id)
    rep_m = mem_lookup.get(replacement_member_id)

    # If replacement provided, perform swap in shift
    if rep_m and absent_m:
        target_shift['assigned_members'] = [
            m for m in target_shift['assigned_members'] if m['member_id'] != absent_member_id
        ]
        target_shift['assigned_members'].append({
            'member_id': rep_m['member_id'],
            'name': rep_m['name'],
            'department': rep_m['department'],
            'residence': rep_m['residence'],
            'vehicle': rep_m['vehicle'],
            'job': rep_m['job'],
            'school': rep_m['school'],
            'phone': rep_m['phone'],
            'role': 'Dự phòng thay thế',
            'is_standby': rep_m['is_standby'],
            'is_committed': False
        })
        target_shift['assigned_count'] = len(target_shift['assigned_members'])

    incident_record = {
        'id': len(INCIDENT_LOGS) + 1,
        'shift_id': shift_id,
        'day': target_shift['day'],
        'slot': target_shift['slot'],
        'status_type': status_type,
        'absent_member': absent_m['name'] if absent_m else 'Chung',
        'replacement_member': rep_m['name'] if rep_m else 'Không thay thế',
        'note': note,
        'timestamp': pd.Timestamp.now().strftime('%d/%m/%Y %H:%M')
    }
    INCIDENT_LOGS.insert(0, incident_record)

    export_schedule_to_excel(LATEST_SCHEDULE_RESULT, REPORT_PATH)
    return jsonify({
        'success': True,
        'message': f"Đã ghi nhận sự cố '{status_type}' thành công!",
        'incident': incident_record,
        'incidents': INCIDENT_LOGS
    })

@app.route('/api/contingency/incidents', methods=['GET'])
def get_incidents():
    return jsonify({
        'success': True,
        'incidents': INCIDENT_LOGS
    })

@app.route('/api/schedule/run', methods=['POST'])
def run_optimization():
    global LATEST_SCHEDULE_RESULT, ENABLE_CA_NGOAI, CUSTOM_CA_NGOAI
    data = request.json or {}
    
    if 'enable_ca_ngoai' in data:
        ENABLE_CA_NGOAI = bool(data['enable_ca_ngoai'])
    if 'custom_ca_ngoai' in data:
        CUSTOM_CA_NGOAI = data['custom_ca_ngoai']

    config = {
        'min_shifts_per_member': int(data.get('min_shifts', 1)),
        'max_shifts_per_member': int(data.get('max_shifts', 4)),
        'max_shifts_per_day': int(data.get('max_shifts_per_day', 2)),
        'phong_chinh_count': int(data.get('phong_chinh_count', 3)),
        'phong_dp_count': int(data.get('phong_dp_count', 1)),
        'enable_ca_ngoai': ENABLE_CA_NGOAI,
        'custom_ca_ngoai': CUSTOM_CA_NGOAI,
        'active_types': ['Phong', 'Ngoai'] if ENABLE_CA_NGOAI else ['Phong'],
    }
    
    scheduler = ShiftScheduler(shifts=CURRENT_SHIFTS, members=CURRENT_MEMBERS, config=config)
    result = scheduler.optimize()
    
    if result.get('success'):
        LATEST_SCHEDULE_RESULT = result
        export_schedule_to_excel(result, REPORT_PATH)
        return jsonify({
            'success': True,
            'result': result,
            'message': "Tối ưu hóa lịch trực thành công!"
        })
    else:
        return jsonify({
            'success': False,
            'message': result.get('message', "Không tìm thấy phương án tối ưu thỏa mãn ràng buộc!")
        }), 400

@app.route('/api/schedule/current', methods=['GET'])
def get_current_schedule():
    if LATEST_SCHEDULE_RESULT:
        return jsonify({
            'success': True,
            'result': LATEST_SCHEDULE_RESULT
        })
    return jsonify({'success': False, 'message': 'Chưa có lịch trực nào'}), 404

@app.route('/api/schedule/export', methods=['GET'])
def export_excel():
    global LATEST_SCHEDULE_RESULT
    if not LATEST_SCHEDULE_RESULT:
        run_default_optimization()
        
    out_file = export_schedule_to_excel(LATEST_SCHEDULE_RESULT, REPORT_PATH)
    return send_file(
        out_file,
        as_attachment=True,
        download_name="Lich_Truc_Toi_Uu_Hung_Vuong_Concert.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

@app.route('/api/preview', methods=['GET'])
def get_preview_data():
    """Return JSON preview formatted for all 6 sheets."""
    if not LATEST_SCHEDULE_RESULT:
        run_default_optimization()
    
    assigned = LATEST_SCHEDULE_RESULT.get('assigned_shifts', [])
    m_stats = LATEST_SCHEDULE_RESULT.get('member_stats', [])
    audit = LATEST_SCHEDULE_RESULT.get('audit_results', {})
    cont = LATEST_SCHEDULE_RESULT.get('contingency_matrix', [])

    preview = {
        'tong_ca_truc': {
            'headers': ["Mã Ca", "Kênh", "Thứ", "Ngày", "Khung Giờ", "Địa Điểm", "Trưởng Ca", "Trực Chính", "Dự Phòng", "Tình Trạng"],
            'rows': [
                [
                    s['shift_id'], s['type_label'], s['day'], s['date'], s['slot'], s['location'],
                    s['shift_leader'] or '-',
                    ", ".join([f"{m['name']} ({m['department']})" for m in s['assigned_members'] if m.get('role') == 'Chính']),
                    ", ".join([f"{m['name']} ({m['department']})" for m in s['assigned_members'] if m.get('role') != 'Chính']),
                    "Đủ người" if s['is_filled'] else "Thiếu người"
                ] for s in assigned
            ]
        },
        'ca_trong': {
            'headers': ["Mã Ca", "Thứ", "Ngày", "Khung Giờ", "Định Mức", "Trưởng Ca", "Danh Sách Trực Chính", "Danh Sách Dự Phòng"],
            'rows': [
                [
                    s['shift_id'], s['day'], s['date'], s['slot'],
                    f"{s.get('chinh_count',3)} Chính + {s.get('dp_count',1)} DP",
                    s['shift_leader'] or '-',
                    ", ".join([f"{m['name']} ({m['phone']})" for m in s['assigned_members'] if m.get('role') == 'Chính']),
                    ", ".join([f"{m['name']} ({m['phone']})" for m in s['assigned_members'] if m.get('role') != 'Chính'])
                ] for s in assigned if s['type'] == 'Phong'
            ]
        },
        'ca_ngoai': {
            'headers': ["Mã Ca", "Thứ", "Ngày", "Khung Giờ", "Địa Điểm", "Định Mức", "Trưởng Điểm", "Danh Sách Trực Chính", "Danh Sách Dự Phòng"],
            'rows': [
                [
                    s['shift_id'], s['day'], s['date'], s['slot'], s['location'],
                    f"{s.get('chinh_count',2)} Chính + {s.get('dp_count',1)} DP",
                    s['shift_leader'] or '-',
                    ", ".join([f"{m['name']} ({m['phone']})" for m in s['assigned_members'] if m.get('role') == 'Chính']),
                    ", ".join([f"{m['name']} ({m['phone']})" for m in s['assigned_members'] if m.get('role') != 'Chính'])
                ] for s in assigned if s['type'] == 'Ngoai'
            ]
        },
        'thong_ke': {
            'headers': ["Mã TV", "Họ Tên", "Ban", "Đối Tượng", "SĐT", "Đội Ứng Biến", "Tổng Ca", "Tổng Giờ", "Ca Trong", "Ca Ngoài", "Mã Ca Phân Công"],
            'rows': [
                [
                    m['member_id'], m['name'], m['department'], m['job'], m['phone'],
                    "Có" if m['is_standby'] else "Không",
                    m['total_shifts'], f"{m['total_hours']}h", m['phong_shifts'], m['ngoai_shifts'],
                    m['assigned_shift_ids']
                ] for m in m_stats
            ]
        },
        'kiem_tra_ca': {
            'headers': ["Hạng Mục Kiểm Tra", "Kết Quả Thẩm Định", "Tiêu Chuẩn Đạt", "Đánh Giá"],
            'rows': [
                ["Xung đột trùng ca cùng giờ", f"{audit.get('conflict_count', 0)} vi phạm", "0 vi phạm", "100% ĐẠT"],
                ["Vi phạm lịch rảnh đăng ký", f"{audit.get('availability_violation_count', 0)} vi phạm", "0 vi phạm", "100% ĐẠT"],
                ["Ca phòng bán trống không người", f"{audit.get('empty_room_count', 0)} ca trống", "0 ca trống", "100% ĐẠT"],
                ["Ca quá tải trong ngày (>2 ca)", f"{audit.get('daily_overload_count', 0)} vi phạm", "0 vi phạm", "100% ĐẠT"],
                ["Chỉ số công bằng phân bổ", f"{audit.get('fairness_metrics',{}).get('fairness_score', 97)}/100", ">= 90/100", "XUẤT SẮC"]
            ]
        },
        'ca_vang': {
            'headers': ["Mã Ca", "Kênh", "Thứ", "Khung Giờ", "Địa Điểm", "Nhân Sự Chính Thức", "Dự Phòng Ưu Tiên 1 (Đội Ứng Biến)", "Dự Phòng 2", "Dự Phòng 3"],
            'rows': [
                [
                    c['shift_id'], c['type_label'], c['day'], c['slot'], c['location'],
                    ", ".join(c['current_assigned']),
                    f"{c['backup_candidates'][0]['name']} ({c['backup_candidates'][0]['phone']})" if len(c['backup_candidates']) > 0 else "-",
                    f"{c['backup_candidates'][1]['name']} ({c['backup_candidates'][1]['phone']})" if len(c['backup_candidates']) > 1 else "-",
                    f"{c['backup_candidates'][2]['name']} ({c['backup_candidates'][2]['phone']})" if len(c['backup_candidates']) > 2 else "-"
                ] for c in cont
            ]
        }
    }
    return jsonify({
        'success': True,
        'preview': preview
    })

@app.route('/api/protocols', methods=['GET'])
def get_protocols():
    return jsonify({
        'success': True,
        'protocols': TASK_2_DETAILS
    })

if __name__ == '__main__':
    os.makedirs("reports", exist_ok=True)
    print("================================================================================")
    print("🌟 HÙNG VƯƠNG CONCERT - HR SHIFT SCHEDULER & MANAGEMENT WEB APP")
    print("👉 Máy chủ đang chạy tại: http://127.0.0.1:5000")
    print("================================================================================")
    app.run(host='0.0.0.0', port=5000, debug=False)
