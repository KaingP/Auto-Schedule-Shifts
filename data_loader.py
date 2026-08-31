import re
import pandas as pd
import numpy as np

DAY_MAP = {
    'thứ 2': 'Thứ 2',
    'thứ hai': 'Thứ 2',
    't2': 'Thứ 2',
    'thứ 3': 'Thứ 3',
    'thứ ba': 'Thứ 3',
    't3': 'Thứ 3',
    'thứ 4': 'Thứ 4',
    'thứ tư': 'Thứ 4',
    't4': 'Thứ 4',
    'thứ 5': 'Thứ 5',
    'thứ năm': 'Thứ 5',
    't5': 'Thứ 5',
    'thứ 6': 'Thứ 6',
    'thứ sáu': 'Thứ 6',
    't6': 'Thứ 6',
    'thứ 7': 'Thứ 7',
    'thứ bảy': 'Thứ 7',
    't7': 'Thứ 7',
    'chủ nhật': 'Chủ Nhật',
    'cn': 'Chủ Nhật',
}

SLOT_KEYS = [
    '7h - 9h',
    '9h - 11h',
    '11h - 13h',
    '13h - 15h',
    '15h - 17h'  # or 15h - 18h
]

def parse_days_from_text(text):
    if not isinstance(text, str) or pd.isna(text):
        return set()
    text_lower = text.lower().strip()
    if 'không rảnh' in text_lower or 'ko rảnh' in text_lower or 'bận' in text_lower:
        return set()
    
    days = set()
    for raw_k, standard_day in DAY_MAP.items():
        # Match whole word pattern or substring in comma-separated list
        pattern = r'\b' + re.escape(raw_k) + r'\b'
        if re.search(pattern, text_lower):
            days.add(standard_day)
    return days

def normalize_time_slot(start_time, end_time):
    """Normalize start and end time into standard slot label."""
    s_str = str(start_time).strip()
    e_str = str(end_time).strip()
    
    # Handle datetime.time or string like '7:00', '07:00:00', '09:00:00'
    if '07:' in s_str or s_str.startswith('7:'):
        return '7h - 9h'
    elif '09:' in s_str or s_str.startswith('9:'):
        return '9h - 11h'
    elif '11:' in s_str:
        return '11h - 13h'
    elif '13:' in s_str:
        return '13h - 15h'
    elif '15:' in s_str:
        return '15h - 17h'
    return f"{s_str} - {e_str}"

def load_shifts_master(file_path="Danh_sach_ca.xlsx"):
    """Load master list of shifts from Danh_sach_ca.xlsx."""
    df_ca = pd.read_excel(file_path, sheet_name='CaTruc')
    shifts = []
    
    for idx, row in df_ca.iterrows():
        shift_id = str(row['Mã ca']).strip()
        shift_type = str(row['Loại']).strip() # 'Phong' or 'Ngoai'
        day_name = str(row['Thứ']).strip()
        date_val = str(row['Ngày']).strip()
        location = str(row['Điểm bán']).strip()
        start_t = row['Bắt đầu']
        end_t = row['Kết thúc']
        slot = normalize_time_slot(start_t, end_t)
        
        try:
            req_count = int(row['Số người trực'])
        except (ValueError, TypeError):
            req_count = 3
            
        shifts.append({
            'shift_id': shift_id,
            'type': 'Phong' if 'phong' in shift_type.lower() else 'Ngoai',
            'type_label': 'Phòng Thanh Niên' if 'phong' in shift_type.lower() else 'Điểm bán ngoài',
            'day': day_name,
            'date': date_val,
            'location': location if location and location != 'nan' else ('Phòng Thanh Niên' if 'phong' in shift_type.lower() else 'Điểm bán ngoài'),
            'start_time': str(start_t)[:5] if len(str(start_t)) >= 5 else str(start_t),
            'end_time': str(end_t)[:5] if len(str(end_t)) >= 5 else str(end_t),
            'slot': slot,
            'required_count': req_count,
            'active': True,
            'note': str(row['Ghi chú']) if pd.notna(row['Ghi chú']) and str(row['Ghi chú']) != 'nan' else ''
        })
    return shifts

def load_members_data(file_path="Danh_sach_dang_ky_truc_ca_50_nguoi.xlsx"):
    """Load 50 members availability and profiles."""
    df = pd.read_excel(file_path)
    members = []
    
    # Identify availability columns
    slot_col_map = {}
    commit_col_map = {}
    
    for col in df.columns:
        col_clean = str(col).strip()
        if 'Lịch rảnh' in col_clean:
            if '7h' in col_clean:
                slot_col_map['7h - 9h'] = col
            elif '9h' in col_clean:
                slot_col_map['9h - 11h'] = col
            elif '11h' in col_clean:
                slot_col_map['11h - 13h'] = col
            elif '13h' in col_clean:
                slot_col_map['13h - 15h'] = col
            elif '15h' in col_clean:
                slot_col_map['15h - 17h'] = col
                
        if 'cam kết' in col_clean.lower():
            if '7h' in col_clean:
                commit_col_map['7h - 9h'] = col
            elif '9h' in col_clean:
                commit_col_map['9h - 11h'] = col
            elif '11h' in col_clean:
                commit_col_map['11h - 13h'] = col
            elif '13h' in col_clean:
                commit_col_map['13h - 15h'] = col
            elif '15h' in col_clean:
                commit_col_map['15h - 17h'] = col

    for idx, row in df.iterrows():
        member_id = f"TV{idx+1:03d}"
        name = str(row['Họ và tên của bạn?']).strip()
        dept = str(row['Bạn là thành viên của ban?']).strip()
        residence = str(row['Nơi sinh sống của bạn']).strip()
        vehicle = str(row['Phương tiện di chuyển bạn thường sử dụng?']).strip()
        job = str(row['Công việc hiện tại']).strip()
        school = str(row['Bạn đang là học sinh trường THPT nào?']).strip() if pd.notna(row['Bạn đang là học sinh trường THPT nào?']) else ''
        phone = str(row['Số điện thoại']).strip()
        if phone.endswith('.0'):
            phone = phone[:-2]
        if len(phone) == 9 and not phone.startswith('0'):
            phone = '0' + phone
            
        flexible_resp = str(row.get('Nếu có nhiều thời gian, bạn có cân nhắc tham gia vào "Đội ứng biến linh hoạt" không?', '')).strip().lower()
        is_standby = 'có' in flexible_resp
        
        # Parse free slots
        availability = {} # {(day, slot): True/False}
        committed_slots = {} # {(day, slot): True/False}
        
        for slot_name, col_name in slot_col_map.items():
            free_days = parse_days_from_text(row.get(col_name, ''))
            for d in ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'Chủ Nhật']:
                availability[(d, slot_name)] = (d in free_days)
                
        for slot_name, col_name in commit_col_map.items():
            commit_days = parse_days_from_text(row.get(col_name, ''))
            for d in ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'Chủ Nhật']:
                committed_slots[(d, slot_name)] = (d in commit_days)
                # If committed, definitely available
                if d in commit_days:
                    availability[(d, slot_name)] = True

        # Calculate max weekly shifts recommendation based on job & availability
        total_free_slots = sum(1 for v in availability.values() if v)
        if 'học sinh' in job.lower():
            max_shifts = min(5, max(2, total_free_slots // 3))
            min_shifts = 1
        elif 'sinh viên' in job.lower():
            max_shifts = min(6, max(2, total_free_slots // 2))
            min_shifts = 2
        else: # Người đi làm
            max_shifts = min(4, max(1, total_free_slots // 4))
            min_shifts = 1

        members.append({
            'member_id': member_id,
            'name': name,
            'department': dept,
            'residence': residence,
            'vehicle': vehicle,
            'job': job,
            'school': school,
            'phone': phone,
            'is_standby': is_standby,
            'availability': availability,
            'committed_slots': committed_slots,
            'total_free_slots': total_free_slots,
            'min_shifts': min_shifts,
            'max_shifts': max_shifts
        })
        
    return members
