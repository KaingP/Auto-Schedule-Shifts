import os
import sys
import json

sys.stdout.reconfigure(encoding='utf-8')

from flask import Flask, render_template, request, jsonify, send_file
from data_loader import load_shifts_master, load_members_data
from scheduler_engine import ShiftScheduler
from excel_exporter import export_schedule_to_excel
from risk_and_hr_protocols import TASK_2_DETAILS

app = Flask(__name__)

# Global runtime state
CURRENT_SHIFTS = load_shifts_master()
CURRENT_MEMBERS = load_members_data()
LATEST_SCHEDULE_RESULT = None
REPORT_PATH = "reports/Lich_Truc_Toi_Uu_Hung_Vuong_Concert.xlsx"

# Initial run at startup
initial_scheduler = ShiftScheduler(shifts=CURRENT_SHIFTS, members=CURRENT_MEMBERS)
LATEST_SCHEDULE_RESULT = initial_scheduler.optimize()
if LATEST_SCHEDULE_RESULT.get('success'):
    export_schedule_to_excel(LATEST_SCHEDULE_RESULT, REPORT_PATH)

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
    # Sanitize availability tuple keys for JSON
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

@app.route('/api/schedule/run', methods=['POST'])
def run_optimization():
    global LATEST_SCHEDULE_RESULT
    data = request.json or {}
    
    config = {
        'min_shifts_per_member': int(data.get('min_shifts', 1)),
        'max_shifts_per_member': int(data.get('max_shifts', 4)),
        'max_shifts_per_day': int(data.get('max_shifts_per_day', 2)),
        'active_types': data.get('active_types', ['Phong', 'Ngoai']),
        'custom_demands': data.get('custom_demands', {}),
        'active_shift_ids': data.get('active_shift_ids', None)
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
        scheduler = ShiftScheduler(shifts=CURRENT_SHIFTS, members=CURRENT_MEMBERS)
        LATEST_SCHEDULE_RESULT = scheduler.optimize()
        
    out_file = export_schedule_to_excel(LATEST_SCHEDULE_RESULT, REPORT_PATH)
    return send_file(
        out_file,
        as_attachment=True,
        download_name="Lich_Truc_Toi_Uu_Hung_Vuong_Concert.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

@app.route('/api/protocols', methods=['GET'])
def get_protocols():
    return jsonify({
        'success': True,
        'protocols': TASK_2_DETAILS
    })

@app.route('/api/swap', methods=['POST'])
def swap_shifts():
    """Manual shift swap simulation and validation."""
    data = request.json or {}
    m1_id = data.get('member1_id')
    m2_id = data.get('member2_id')
    shift_id = data.get('shift_id')
    
    if not LATEST_SCHEDULE_RESULT:
        return jsonify({'success': False, 'message': 'Chưa có lịch trực'}), 400

    # Validate if m2 is free at this shift
    target_shift = next((s for s in LATEST_SCHEDULE_RESULT['assigned_shifts'] if s['shift_id'] == shift_id), None)
    if not target_shift:
        return jsonify({'success': False, 'message': f'Không tìm thấy ca {shift_id}'}), 404
        
    m2 = next((m for m in CURRENT_MEMBERS if m['member_id'] == m2_id), None)
    if not m2:
        return jsonify({'success': False, 'message': f'Không tìm thấy thành viên {m2_id}'}), 404
        
    is_free = m2['availability'].get((target_shift['day'], target_shift['slot']), False)
    if not is_free:
        return jsonify({
            'success': False,
            'message': f"Cảnh báo: Thành viên {m2['name']} KHÔNG rảnh vào {target_shift['day']} khung {target_shift['slot']}!"
        }), 400

    return jsonify({
        'success': True,
        'message': f"Hợp lệ! Thành viên {m2['name']} có thể thay thế ca {shift_id} vào {target_shift['day']} ({target_shift['slot']})."
    })

if __name__ == '__main__':
    os.makedirs("reports", exist_ok=True)
    print("================================================================================")
    print("🌟 HÙNG VƯƠNG CONCERT - HR SHIFT SCHEDULER & MANAGEMENT WEB APP")
    print("👉 Máy chủ đang chạy tại: http://127.0.0.1:5000")
    print("================================================================================")
    app.run(host='0.0.0.0', port=5000, debug=False)
