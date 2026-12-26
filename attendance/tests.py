from datetime import date, timedelta
from django.test import TestCase, Client
from django.urls import reverse
from schools.models import School, AcademicSession
from accounts.models import User
from academics.models import Class, Section
from students.models import Student
from attendance.models import StudentAttendance


class DayWiseAttendanceTest(TestCase):
    def setUp(self):
        self.school = School.objects.create(
            name="Angle Public School",
            code="APS01",
            email="info@aps01.edu",
            phone="9988776655",
            address="Main Road"
        )
        self.session = AcademicSession.objects.create(
            school=self.school,
            name="2026-2027",
            start_date=date(2026, 4, 1),
            end_date=date(2027, 3, 31),
            is_current=True
        )
        self.cls = Class.objects.create(school=self.school, name="Class 5")
        self.sec = Section.objects.create(school=self.school, class_level=self.cls, name="A")

        self.student_user = User.objects.create_user(
            username="amol_student",
            password="password123",
            role="STUDENT",
            school=self.school
        )
        self.student = Student.objects.create(
            school=self.school,
            user=self.student_user,
            admission_no="APS-101",
            roll_no="101",
            first_name="Amol",
            last_name="Singh",
            dob=date(2015, 5, 10),
            academic_session=self.session,
            current_class=self.cls,
            current_section=self.sec
        )

        self.today = date.today()
        self.yesterday = self.today - timedelta(days=1)

        StudentAttendance.objects.create(
            school=self.school,
            academic_session=self.session,
            date=self.today,
            class_level=self.cls,
            section=self.sec,
            student=self.student,
            status='P',
            remarks='On time'
        )
        StudentAttendance.objects.create(
            school=self.school,
            academic_session=self.session,
            date=self.yesterday,
            class_level=self.cls,
            section=self.sec,
            student=self.student,
            status='A',
            remarks='Sick leave'
        )
        self.client = Client()

    def test_my_attendance_calendar_renders_daywise(self):
        self.client.login(username="amol_student", password="password123")
        url = reverse('my_attendance')
        res = self.client.get(f"{url}?month={self.today.month}&year={self.today.year}")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Day-Wise Attendance Tracker")
        self.assertContains(res, "On time")
        self.assertContains(res, "Sick leave")
        self.assertContains(res, "50.0%")

    def test_student_dashboard_prioritizes_daywise_attendance_and_homework_before_fees(self):
        self.client.login(username="amol_student", password="password123")
        res = self.client.get(reverse('dashboard'))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode('utf-8')
        att_pos = html.find("Day-Wise Attendance Tracker")
        hw_pos = html.find("Homework & Assignments")
        fee_pos = html.find("Student Fee Section & Payment History")
        self.assertGreater(att_pos, -1)
        self.assertGreater(hw_pos, -1)
        self.assertGreater(fee_pos, -1)
        self.assertLess(att_pos, fee_pos)
        self.assertLess(hw_pos, fee_pos)
