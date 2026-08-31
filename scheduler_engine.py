import math
from collections import defaultdict
from ortools.sat.python import cp_model
from data_loader import load_shifts_master, load_members_data, normalize_time_slot

class ShiftScheduler:
    def __init__(self, shifts=None, members=None, config=None):
        self.shifts = shifts if shifts is not None else load_shifts_master()
        self.members = members if members is not None else load_members_data()
        self.config = {
            'min_shifts_per_member': 1,
            'max_shifts_per_member': 4,
            'max_shifts_per_day': 2,
            'phong_chinh_count': 3,
            'phong_dp_count': 1,
            'enable_ca_ngoai': True,
            'custom_ca_ngoai': [], # List of custom outside shifts
            'weight_committed': 15,
            'weight_fairness': 8,
            'weight_dept_diversity': 4,
            'weight_transport': 3,
            'weight_standby_balance': 2,
            'active_types': ['Phong', 'Ngoai'],
            'custom_demands': {},
            'active_shift_ids': None,
        }
        if config:
            self.config.update(config)

    def optimize(self):
        model = cp_model.CpModel()
        
        # 1. Build list of active shifts
        active_shifts = []
        
        # Add Room Shifts (Phòng Thanh Niên)
        phong_shifts = [s for s in self.shifts if s['type'] == 'Phong']
        for s in phong_shifts:
            s_copy = dict(s)
            chinh_req = self.config.get('phong_chinh_count', s.get('required_count', 3))
            dp_req = self.config.get('phong_dp_count', 1)
            s_copy['chinh_count'] = chinh_req
            s_copy['dp_count'] = dp_req
            s_copy['required_count'] = chinh_req + dp_req
            active_shifts.append(s_copy)
            
        # Add Outside Shifts (Ca Ngoài) if enabled
        if self.config.get('enable_ca_ngoai', True):
            custom_ngoai = self.config.get('custom_ca_ngoai', [])
            if custom_ngoai and len(custom_ngoai) > 0:
                for idx, c in enumerate(custom_ngoai):
                    c_id = c.get('id', f"NGOAI_{idx+1:02d}")
                    c_day = c.get('day', 'Thứ 7')
                    c_start = c.get('start_time', '17:00')
                    c_end = c.get('end_time', '19:30')
                    c_slot = normalize_time_slot(c_start, c_end)
                    chinh_n = int(c.get('chinh', 2))
                    dp_n = int(c.get('dp', 1))
                    
                    active_shifts.append({
                        'shift_id': c_id,
                        'type': 'Ngoai',
                        'type_label': 'Điểm bán ngoài',
                        'day': c_day,
                        'date': c.get('date', 'Tuần F&B'),
                        'location': c.get('name', f"Điểm ngoài {idx+1}"),
                        'start_time': c_start,
                        'end_time': c_end,
                        'slot': c_slot,
                        'chinh_count': chinh_n,
                        'dp_count': dp_n,
                        'required_count': chinh_n + dp_n,
                        'active': True,
                        'note': c.get('note', '')
                    })
            else:
                # Use default master list outside shifts
                ngoai_shifts = [s for s in self.shifts if s['type'] == 'Ngoai']
                for s in ngoai_shifts:
                    s_copy = dict(s)
                    s_copy['chinh_count'] = max(1, s.get('required_count', 3) - 1)
                    s_copy['dp_count'] = 1
                    s_copy['required_count'] = s_copy['chinh_count'] + s_copy['dp_count']
                    active_shifts.append(s_copy)

        num_members = len(self.members)
        num_shifts = len(active_shifts)
        
        if num_shifts == 0 or num_members == 0:
            return {'status': 'NO_SHIFTS', 'assignments': [], 'stats': {}, 'audit': {}}

        # Decision variables: x[i, s] = 1 if member i assigned to shift s
        x = {}
        for i, member in enumerate(self.members):
            for j, shift in enumerate(active_shifts):
                x[i, j] = model.NewBoolVar(f"x_{i}_{j}")
                
        # Hard Constraint 1: Availability
        for i, member in enumerate(self.members):
            for j, shift in enumerate(active_shifts):
                day = shift['day']
                slot = shift['slot']
                # If slot is custom (e.g. 17h-19h30), map to closest slot (15h-17h/18h)
                lookup_slot = slot if slot in member['availability'] else ('15h - 17h' if '17' in slot or '18' in slot or '19' in slot else slot)
                is_free = member['availability'].get((day, lookup_slot), False)
                if not is_free:
                    model.Add(x[i, j] == 0)

        # Hard Constraint 2: No double-booking across channels (Ca Trong & Ca Ngoai) at same day & slot
        day_slot_groups = defaultdict(list)
        for j, shift in enumerate(active_shifts):
            day_slot_groups[(shift['day'], shift['slot'])].append(j)
            
        for i in range(num_members):
            for (day, slot), shift_indices in day_slot_groups.items():
                if len(shift_indices) > 1:
                    model.Add(sum(x[i, j] for j in shift_indices) <= 1)

        # Hard Constraint 3: Max shifts per day for a member
        day_groups = defaultdict(list)
        for j, shift in enumerate(active_shifts):
            day_groups[shift['day']].append(j)
            
        max_per_day = self.config.get('max_shifts_per_day', 2)
        for i in range(num_members):
            for day, shift_indices in day_groups.items():
                model.Add(sum(x[i, j] for j in shift_indices) <= max_per_day)

        # Hard Constraint 4: Shift Demand (Cover requirements, prioritize never leaving room empty)
        slack_under = {}
        for j, shift in enumerate(active_shifts):
            req = shift['required_count']
            slack_under[j] = model.NewIntVar(0, req, f"slack_under_{j}")
            model.Add(sum(x[i, j] for i in range(num_members)) + slack_under[j] >= req)
            model.Add(sum(x[i, j] for i in range(num_members)) <= req)

        # Hard Constraint 5: Member weekly shift bounds & fairness
        total_demand = sum(s['required_count'] for s in active_shifts)
        target_avg = max(1, round(total_demand / num_members))
        
        member_total_shifts = {}
        for i, member in enumerate(self.members):
            member_total_shifts[i] = model.NewIntVar(0, 10, f"tot_{i}")
            model.Add(member_total_shifts[i] == sum(x[i, j] for j in range(num_shifts)))
            
            min_s = self.config.get('min_shifts_per_member', 1)
            max_s = self.config.get('max_shifts_per_member', 4)
            free_count = sum(1 for (d, sl), free in member['availability'].items() if free)
            eff_max = min(max_s, free_count)
            
            if eff_max >= 1:
                model.Add(member_total_shifts[i] <= eff_max)

        # Objective Function Terms
        obj_terms = []
        
        for j in range(num_shifts):
            is_phong = active_shifts[j]['type'] == 'Phong'
            penalty = 1200 if is_phong else 800
            obj_terms.append(-penalty * slack_under[j])

        w_commit = self.config.get('weight_committed', 15)
        for i, member in enumerate(self.members):
            for j, shift in enumerate(active_shifts):
                day = shift['day']
                slot = shift['slot']
                lookup_slot = slot if slot in member['committed_slots'] else ('15h - 17h' if '17' in slot or '18' in slot or '19' in slot else slot)
                if member['committed_slots'].get((day, lookup_slot), False):
                    obj_terms.append(w_commit * x[i, j])

        w_fair = self.config.get('weight_fairness', 8)
        for i in range(num_members):
            dev = model.NewIntVar(0, 10, f"dev_{i}")
            model.Add(dev >= member_total_shifts[i] - target_avg)
            model.Add(dev >= target_avg - member_total_shifts[i])
            obj_terms.append(-w_fair * dev)

        w_trans = self.config.get('weight_transport', 3)
        for i, member in enumerate(self.members):
            has_vehicle = 'xe máy' in member['vehicle'].lower() or 'tự đi' in member['vehicle'].lower()
            for j, shift in enumerate(active_shifts):
                if shift['slot'] == '7h - 9h' and has_vehicle:
                    obj_terms.append(w_trans * x[i, j])

        model.Maximize(sum(obj_terms))
        
        # Solve with CP-SAT
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 15.0
        solver.parameters.num_workers = 4
        status = solver.Solve(model)
        
        status_name = solver.StatusName(status)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return {
                'success': False,
                'status': status_name,
                'message': f"Solver không tìm thấy nghiệm khả thi: {status_name}"
            }

        # Extract assignments and designate Trực Chính vs Dự Phòng
        assigned_shifts = []
        member_assigned_map = defaultdict(list)
        
        for j, shift in enumerate(active_shifts):
            raw_assigned = []
            for i, member in enumerate(self.members):
                if solver.Value(x[i, j]) == 1:
                    raw_assigned.append(member)
                    
            # Sort assigned members: regular committed members first, then standby members
            raw_assigned.sort(key=lambda m: (
                not m['committed_slots'].get((shift['day'], shift['slot']), False),
                m['is_standby'],
                m['name']
            ))

            chinh_needed = shift.get('chinh_count', max(1, len(raw_assigned) - 1))
            
            assigned_members = []
            for idx_m, m in enumerate(raw_assigned):
                role = 'Chính' if idx_m < chinh_needed else 'Dự phòng'
                assigned_members.append({
                    'member_id': m['member_id'],
                    'name': m['name'],
                    'department': m['department'],
                    'residence': m['residence'],
                    'vehicle': m['vehicle'],
                    'job': m['job'],
                    'school': m['school'],
                    'phone': m['phone'],
                    'role': role,
                    'is_standby': m['is_standby'],
                    'is_committed': m['committed_slots'].get((shift['day'], shift['slot']), False)
                })
                member_assigned_map[m['member_id']].append(shift['shift_id'])
                    
            # Identify shift leader (Trưởng ca: prefer Nhân sự or Sự kiện with experience)
            shift_leader = None
            if assigned_members:
                hr_members = [m for m in assigned_members if ('Nhân sự' in m['department'] or 'Sự kiện' in m['department']) and m['role'] == 'Chính']
                if hr_members:
                    shift_leader = hr_members[0]['name']
                else:
                    chinh_members = [m for m in assigned_members if m['role'] == 'Chính']
                    shift_leader = chinh_members[0]['name'] if chinh_members else assigned_members[0]['name']

            assigned_shift_data = dict(shift)
            assigned_shift_data['assigned_members'] = assigned_members
            assigned_shift_data['assigned_count'] = len(assigned_members)
            assigned_shift_data['chinh_assigned_count'] = sum(1 for m in assigned_members if m['role'] == 'Chính')
            assigned_shift_data['dp_assigned_count'] = sum(1 for m in assigned_members if m['role'] == 'Dự phòng')
            assigned_shift_data['shift_leader'] = shift_leader
            assigned_shift_data['is_filled'] = len(assigned_members) >= shift['required_count']
            assigned_shifts.append(assigned_shift_data)

        # Compile member statistics
        member_stats = []
        for member in self.members:
            m_id = member['member_id']
            assigned_ids = member_assigned_map.get(m_id, [])
            shifts_assigned = [s for s in assigned_shifts if s['shift_id'] in assigned_ids]
            
            phong_count = sum(1 for s in shifts_assigned if s['type'] == 'Phong')
            ngoai_count = sum(1 for s in shifts_assigned if s['type'] == 'Ngoai')
            commit_matched = sum(1 for s in shifts_assigned if member['committed_slots'].get((s['day'], s['slot']), False))
            
            member_stats.append({
                'member_id': m_id,
                'name': member['name'],
                'department': member['department'],
                'residence': member['residence'],
                'job': member['job'],
                'school': member['school'],
                'phone': member['phone'],
                'is_standby': member['is_standby'],
                'total_shifts': len(assigned_ids),
                'total_hours': len(assigned_ids) * 2,
                'phong_shifts': phong_count,
                'ngoai_shifts': ngoai_count,
                'committed_matched': commit_matched,
                'assigned_shift_ids': ", ".join(assigned_ids),
                'assigned_shifts_detail': shifts_assigned
            })

        audit_results = self.run_audit(assigned_shifts, member_stats)
        contingency_matrix = self.build_contingency(assigned_shifts)

        return {
            'success': True,
            'status': status_name,
            'assigned_shifts': assigned_shifts,
            'member_stats': member_stats,
            'audit_results': audit_results,
            'contingency_matrix': contingency_matrix,
            'summary': {
                'total_active_shifts': len(active_shifts),
                'total_assignments': sum(s['assigned_count'] for s in assigned_shifts),
                'total_members': num_members,
                'avg_shifts_per_member': round(sum(m['total_shifts'] for m in member_stats) / num_members, 2),
                'phong_shifts_filled': sum(1 for s in assigned_shifts if s['type'] == 'Phong' and s['is_filled']),
                'total_phong_shifts': sum(1 for s in assigned_shifts if s['type'] == 'Phong'),
                'ngoai_shifts_filled': sum(1 for s in assigned_shifts if s['type'] == 'Ngoai' and s['is_filled']),
                'total_ngoai_shifts': sum(1 for s in assigned_shifts if s['type'] == 'Ngoai'),
            }
        }

    def run_audit(self, assigned_shifts, member_stats):
        conflicts = []
        availability_violations = []
        daily_overloads = []
        empty_rooms = []
        
        member_time_map = defaultdict(list)
        for s in assigned_shifts:
            for m in s['assigned_members']:
                key = (m['member_id'], s['day'], s['slot'])
                member_time_map[key].append(s['shift_id'])
                
        for (m_id, day, slot), s_ids in member_time_map.items():
            if len(s_ids) > 1:
                conflicts.append({
                    'member_id': m_id,
                    'day': day,
                    'slot': slot,
                    'shift_ids': s_ids,
                    'description': f"Thành viên {m_id} bị trùng ca vào {day} khung {slot}: {', '.join(s_ids)}"
                })

        mem_lookup = {m['member_id']: m for m in self.members}
        for s in assigned_shifts:
            for m in s['assigned_members']:
                orig = mem_lookup.get(m['member_id'])
                if orig:
                    lookup_slot = s['slot'] if s['slot'] in orig['availability'] else ('15h - 17h' if '17' in s['slot'] or '18' in s['slot'] or '19' in s['slot'] else s['slot'])
                    if not orig['availability'].get((s['day'], lookup_slot), False):
                        availability_violations.append({
                            'member_id': m['member_id'],
                            'name': m['name'],
                            'shift_id': s['shift_id'],
                            'day': s['day'],
                            'slot': s['slot']
                        })

        for s in assigned_shifts:
            if s['type'] == 'Phong' and s['assigned_count'] == 0:
                empty_rooms.append({
                    'shift_id': s['shift_id'],
                    'day': s['day'],
                    'slot': s['slot'],
                    'required': s['required_count']
                })

        member_day_map = defaultdict(lambda: defaultdict(int))
        for s in assigned_shifts:
            for m in s['assigned_members']:
                member_day_map[m['member_id']][s['day']] += 1
                
        for m_id, days in member_day_map.items():
            for day, cnt in days.items():
                if cnt > self.config.get('max_shifts_per_day', 2):
                    daily_overloads.append({
                        'member_id': m_id,
                        'day': day,
                        'count': cnt
                    })

        shift_counts = [m['total_shifts'] for m in member_stats]
        min_c = min(shift_counts) if shift_counts else 0
        max_c = max(shift_counts) if shift_counts else 0
        mean_c = sum(shift_counts) / len(shift_counts) if shift_counts else 0
        variance = sum((c - mean_c) ** 2 for c in shift_counts) / len(shift_counts) if shift_counts else 0
        std_dev = math.sqrt(variance)

        is_passed = (len(conflicts) == 0 and len(availability_violations) == 0 and len(empty_rooms) == 0)

        return {
            'is_passed': is_passed,
            'conflict_count': len(conflicts),
            'conflicts': conflicts,
            'availability_violation_count': len(availability_violations),
            'availability_violations': availability_violations,
            'empty_room_count': len(empty_rooms),
            'empty_rooms': empty_rooms,
            'daily_overload_count': len(daily_overloads),
            'daily_overloads': daily_overloads,
            'fairness_metrics': {
                'min_shifts': min_c,
                'max_shifts': max_c,
                'avg_shifts': round(mean_c, 2),
                'std_dev': round(std_dev, 2),
                'fairness_score': max(0, round(100 - std_dev * 15, 1))
            }
        }

    def build_contingency(self, assigned_shifts):
        contingency = []
        for s in assigned_shifts:
            assigned_m_ids = {m['member_id'] for m in s['assigned_members']}
            backups = []
            
            for m in self.members:
                if m['member_id'] in assigned_m_ids:
                    continue
                lookup_slot = s['slot'] if s['slot'] in m['availability'] else ('15h - 17h' if '17' in s['slot'] or '18' in s['slot'] or '19' in s['slot'] else s['slot'])
                if m['availability'].get((s['day'], lookup_slot), False):
                    backups.append({
                        'member_id': m['member_id'],
                        'name': m['name'],
                        'department': m['department'],
                        'phone': m['phone'],
                        'is_standby': m['is_standby'],
                        'job': m['job'],
                        'vehicle': m['vehicle'],
                        'priority': 1 if m['is_standby'] else 2
                    })
                    
            backups.sort(key=lambda x: (x['priority'], x['name']))
            
            contingency.append({
                'shift_id': s['shift_id'],
                'type': s['type'],
                'type_label': s['type_label'],
                'day': s['day'],
                'date': s['date'],
                'slot': s['slot'],
                'location': s['location'],
                'current_assigned': [f"{m['name']} ({m['role']})" for m in s['assigned_members']],
                'backup_candidates': backups[:8],
                'total_available_backups': len(backups)
            })
        return contingency
