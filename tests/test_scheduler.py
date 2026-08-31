import os
import unittest
import openpyxl
from data_loader import load_shifts_master, load_members_data
from scheduler_engine import ShiftScheduler
from excel_exporter import export_schedule_to_excel

class TestShiftScheduler(unittest.TestCase):
    def setUp(self):
        self.shifts = load_shifts_master("Danh_sach_ca.xlsx")
        self.members = load_members_data("Danh_sach_dang_ky_truc_ca_50_nguoi.xlsx")

    def test_data_loading(self):
        self.assertEqual(len(self.shifts), 70)
        self.assertEqual(len(self.members), 50)
        
        # Verify 35 phong and 35 ngoai shifts
        phong_shifts = [s for s in self.shifts if s['type'] == 'Phong']
        ngoai_shifts = [s for s in self.shifts if s['type'] == 'Ngoai']
        self.assertEqual(len(phong_shifts), 35)
        self.assertEqual(len(ngoai_shifts), 35)

    def test_optimization_solver(self):
        scheduler = ShiftScheduler(shifts=self.shifts, members=self.members)
        result = scheduler.optimize()
        
        self.assertTrue(result['success'])
        self.assertIn(result['status'], ['OPTIMAL', 'FEASIBLE'])
        
        audit = result['audit_results']
        # Double booking must be 0
        self.assertEqual(audit['conflict_count'], 0)
        # Availability violations must be 0
        self.assertEqual(audit['availability_violation_count'], 0)
        # Empty room must be 0
        self.assertEqual(audit['empty_room_count'], 0)
        # Daily overloads must be 0
        self.assertEqual(audit['daily_overload_count'], 0)

    def test_excel_export_6_sheets(self):
        scheduler = ShiftScheduler(shifts=self.shifts, members=self.members)
        result = scheduler.optimize()
        test_out = "reports/test_output.xlsx"
        
        export_schedule_to_excel(result, test_out)
        self.assertTrue(os.path.exists(test_out))
        
        wb = openpyxl.load_workbook(test_out)
        required_sheets = ['Tổng ca trực', 'ca trong', 'ca ngoài', 'thống kê', 'kiểm tra ca', 'ca vắng']
        
        for s in required_sheets:
            self.assertIn(s, wb.sheetnames, f"Missing required sheet: {s}")
            
        wb.close()

if __name__ == '__main__':
    unittest.main()
