import math
from collections import defaultdict
from ortools.sat.python import cp_model
from data_loader import load_shifts_master, load_members_data

class ShiftScheduler:
    def __init__(self, shifts=None, members=None, config=None):
        self.shifts = shifts if shifts is not None else load_shifts_master()
        self.members = members if members is not None else load_members_data()
        self.config = {
            'min_shifts_per_member': 1,
            'max_shifts_per_member': 4,
            'max_shifts_per_day': 2,
            'weight_committed': 15,
            'weight_fairness': 8,
            'weight_dept_diversity': 4,
            'weight_transport': 3,
            'weight_standby_balance': 2,
            'active_types': ['Phong', 'Ngoai'], # Can toggle 'Phong', 'Ngoai'
            'custom_demands': {}, # {shift_id: new_count}
            'active_shift_ids': None, # None means all active
        }
        if config:
            self.config.update(config)

    def optimize(self):
        model = cp_model.CpModel()
        
        # 1. Filter active shifts
        active_shifts = []
        for s in self.shifts:
            if self.config.get('active_types') and s['type'] not in self.config['active_types']:
                continue
            if self.config.get('active_shift_ids') is not None and s['shift_id'] not in self.config['active_shift_ids']:
                continue
            
            # Apply custom demand if specified
            s_copy = dict(s)
            if s['shift_id'] in self.config.get('custom_demands', {}):
                s_copy['required_count'] = int(self.config['custom_demands'][s['shift_id']])
            active_shifts.append(s_copy)
            
        num_members = len(self.members)
        num_shifts = len(active_shifts)
        
        if num_shifts == 0:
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
                is_free = member['availability'].get((day, slot), False)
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
        # We allow small slack with heavy penalty if total workforce is constrained, to guarantee solution
        slack_under = {}
        for j, shift in enumerate(active_shifts):
            req = shift['required_count']
            slack_under[j] = model.NewIntVar(0, req, f"slack_under_{j}")
            model.Add(sum(x[i, j] for i in range(num_members)) + slack_under[j] >= req)
            # Upper bound: do not overstaff more than required
            model.Add(sum(x[i, j] for i in range(num_members)) <= req)

        # Hard Constraint 5: Member weekly shift bounds
        total_demand = sum(s['required_count'] for s in active_shifts)
        target_avg = max(1, round(total_demand / num_members))
        
        member_total_shifts = {}
        for i, member in enumerate(self.members):
            member_total_shifts[i] = model.NewIntVar(0, 10, f"tot_{i}")
            model.Add(member_total_shifts[i] == sum(x[i, j] for j in range(num_shifts)))
            
            # Bound according to member capability & config
            min_s = self.config.get('min_shifts_per_member', 1)
            max_s = self.config.get('max_shifts_per_member', 4)
            # If member has very few free slots, adjust min_s
            free_count = sum(1 for (d, sl), free in member['availability'].items() if free)
            eff_min = min(min_s, free_count)
            eff_max = min(max_s, free_count)
            
            if eff_max >= eff_min:
                model.Add(member_total_shifts[i] <= eff_max)
                # Allow soft lower bound if free_count is low

        # Objective Function Terms
        obj_terms = []
        
        # 1. Heavy penalty for understaffing (ensure 100% shifts filled)
        for j in range(num_shifts):
            # If Phòng Thanh Niên, higher penalty to ensure 'Không để phòng trống'
            is_phong = active_shifts[j]['type'] == 'Phong'
            penalty = 1000 if is_phong else 800
            obj_terms.append(-penalty * slack_under[j])

        # 2. Preference: Reward committed slots
        w_commit = self.config.get('weight_committed', 15)
        for i, member in enumerate(self.members):
            for j, shift in enumerate(active_shifts):
                day = shift['day']
                slot = shift['slot']
                if member['committed_slots'].get((day, slot), False):
                    obj_terms.append(w_commit * x[i, j])

        # 3. Workload Fairness: Penalize deviation from target average
        w_fair = self.config.get('weight_fairness', 8)
        for i in range(num_members):
            dev = model.NewIntVar(0, 10, f"dev_{i}")
            model.Add(dev >= member_total_shifts[i] - target_avg)
            model.Add(dev >= target_avg - member_total_shifts[i])
            obj_terms.append(-w_fair * dev)

        # 4. Department diversity bonus: encourage members from different depts
        w_dept = self.config.get('weight_dept_diversity', 4)
        # 5. Transport bonus: members with motorbike or residing in Dĩ An/Thủ Dầu Một for early shifts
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
                'message': f"Solver cannot find feasible solution: {status_name}"
            }

        # Extract assignments
        assigned_shifts = []
        member_assigned_map = defaultdict(list)
        
        for j, shift in enumerate(active_shifts):
            assigned_members = []
            for i, member in enumerate(self.members):
                if solver.Value(x[i, j]) == 1:
                    assigned_members.append({
                        'member_id': member['member_id'],
                        'name': member['name'],
                        'department': member['department'],
                        'residence': member['residence'],
                        'vehicle': member['vehicle'],
                        'job': member['job'],
                        'school': member['school'],
                        'phone': member['phone'],
                        'is_standby': member['is_standby'],
                        'is_committed': member['committed_slots'].get((shift['day'], shift['slot']), False)
                    })
                    member_assigned_map[member['member_id']].append(shift['shift_id'])
                    
            # Identify shift leader (Trưởng ca: prefer Nhân sự or Sự kiện with experience)
            shift_leader = None
            if assigned_members:
                # Prioritize Ban Nhân sự or Ban Sự kiện as Shift Leader
                hr_members = [m for m in assigned_members if 'Nhân sự' in m['department'] or 'Sự kiện' in m['department']]
                shift_leader = hr_members[0]['name'] if hr_members else assigned_members[0]['name']

            assigned_shift_data = dict(shift)
            assigned_shift_data['assigned_members'] = assigned_members
            assigned_shift_data['assigned_count'] = len(assigned_members)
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
                'total_hours': len(assigned_ids) * 2, # Each shift is 2 hours
                'phong_shifts': phong_count,
                'ngoai_shifts': ngoai_count,
                'committed_matched': commit_matched,
                'assigned_shift_ids': ", ".join(assigned_ids),
                'assigned_shifts_detail': shifts_assigned
            })

        # Run automated audit checks
        audit_results = self.run_audit(assigned_shifts, member_stats)
        
        # Build contingency replacement matrix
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
        """Perform comprehensive audit checks on schedule validity and quality."""
        conflicts = []
        availability_violations = []
        daily_overloads = []
        empty_rooms = []
        
        # Check double booking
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

        # Check availability violations
        mem_lookup = {m['member_id']: m for m in self.members}
        for s in assigned_shifts:
            for m in s['assigned_members']:
                orig = mem_lookup[m['member_id']]
                if not orig['availability'].get((s['day'], s['slot']), False):
                    availability_violations.append({
                        'member_id': m['member_id'],
                        'name': m['name'],
                        'shift_id': s['shift_id'],
                        'day': s['day'],
                        'slot': s['slot']
                    })

        # Check empty rooms in Phòng Thanh Niên
        for s in assigned_shifts:
            if s['type'] == 'Phong' and s['assigned_count'] == 0:
                empty_rooms.append({
                    'shift_id': s['shift_id'],
                    'day': s['day'],
                    'slot': s['slot'],
                    'required': s['required_count']
                })

        # Check daily overloads (> 2 shifts per day)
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
        """Pre-compute available backup pool for each shift to handle absences."""
        contingency = []
        for s in assigned_shifts:
            assigned_m_ids = {m['member_id'] for m in s['assigned_members']}
            backups = []
            
            for m in self.members:
                if m['member_id'] in assigned_m_ids:
                    continue
                # Check if free at that slot
                if m['availability'].get((s['day'], s['slot']), False):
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
                    
            # Sort: standby team first, then others
            backups.sort(key=lambda x: (x['priority'], x['name']))
            
            contingency.append({
                'shift_id': s['shift_id'],
                'type': s['type'],
                'type_label': s['type_label'],
                'day': s['day'],
                'date': s['date'],
                'slot': s['slot'],
                'location': s['location'],
                'current_assigned': [m['name'] for m in s['assigned_members']],
                'backup_candidates': backups[:6], # Top 6 recommendations
                'total_available_backups': len(backups)
            })
        return contingency
