from datetime import date
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from attendance.models import StudentAttendance
from students.models import Student
from academics.models import Class, Section
from schools.models import AcademicSession

@login_required
def mark_attendance_view(request):
    class_id = request.GET.get('class_id')
    section_id = request.GET.get('section_id')
    attendance_date_str = request.GET.get('date', str(date.today()))

    classes = Class.objects.filter(school=request.school)
    sections = Section.objects.filter(school=request.school)
    active_session = AcademicSession.objects.filter(school=request.school, is_current=True).first()

    students = []
    existing_attendance = {}

    if class_id and section_id:
        students = Student.objects.filter(school=request.school, current_class_id=class_id, current_section_id=section_id, status='ACTIVE')
        records = StudentAttendance.objects.filter(
            school=request.school,
            class_level_id=class_id,
            section_id=section_id,
            date=attendance_date_str
        )
        existing_attendance = {r.student_id: r.status for r in records}

    if request.method == 'POST':
        if request.school and not request.school.is_active:
            messages.error(request, f"Cannot mark attendance: School branch '{request.school.name}' is currently INACTIVE.")
            return redirect('mark_attendance')

        class_id = request.POST.get('class_id')
        section_id = request.POST.get('section_id')
        attendance_date_str = request.POST.get('date')

        if not active_session:
            messages.error(request, "No active academic session found for this school.")
            return redirect('mark_attendance')

        students = Student.objects.filter(school=request.school, current_class_id=class_id, current_section_id=section_id, status='ACTIVE')
        saved_count = 0

        for student in students:
            status_val = request.POST.get(f'status_{student.id}', 'P')
            remarks_val = request.POST.get(f'remarks_{student.id}', '')

            StudentAttendance.objects.update_or_create(
                school=request.school,
                academic_session=active_session,
                date=attendance_date_str,
                student=student,
                defaults={
                    'class_level_id': class_id,
                    'section_id': section_id,
                    'status': status_val,
                    'remarks': remarks_val,
                    'marked_by': request.user
                }
            )
            saved_count += 1

        messages.success(request, f"Attendance saved for {saved_count} students on {attendance_date_str}!")
        return redirect(f"/attendance/mark/?class_id={class_id}&section_id={section_id}&date={attendance_date_str}")

    return render(request, 'attendance/mark_attendance.html', {
        'classes': classes,
        'sections': sections,
        'selected_class': class_id,
        'selected_section': section_id,
        'attendance_date': attendance_date_str,
        'students': students,
        'existing_attendance': existing_attendance,
    })


@login_required
def attendance_report_view(request):
    class_id = request.GET.get('class_id')
    section_id = request.GET.get('section_id')
    month = request.GET.get('month', date.today().month)
    year = request.GET.get('year', date.today().year)

    classes = Class.objects.filter(school=request.school)
    sections = Section.objects.filter(school=request.school)

    report_data = []
    if class_id and section_id:
        students = Student.objects.filter(school=request.school, current_class_id=class_id, current_section_id=section_id, status='ACTIVE')
        for student in students:
            atts = StudentAttendance.objects.filter(
                school=request.school,
                student=student,
                date__month=month,
                date__year=year
            )
            total = atts.count()
            present = atts.filter(status='P').count()
            absent = atts.filter(status='A').count()
            leave = atts.filter(status__in=['L', 'LE', 'H']).count()
            pct = round((present / total) * 100, 1) if total > 0 else 100.0

            report_data.append({
                'student': student,
                'total': total,
                'present': present,
                'absent': absent,
                'leave': leave,
                'pct': pct,
            })

    return render(request, 'attendance/attendance_report.html', {
        'classes': classes,
        'sections': sections,
        'selected_class': class_id,
        'selected_section': section_id,
        'report_data': report_data,
        'month': int(month),
        'year': int(year),
    })


@login_required
def my_attendance_view(request):
    """
    Day-wise Attendance Calendar & Detailed History View for Students, Parents, and Staff inspection.
    Displays a color-coded monthly calendar grid (Present, Absent, Late, Leave, Half Day)
    plus chronological date-by-date records and monthly/overall percentages.
    """
    import calendar
    from django.shortcuts import get_object_or_404

    student = None
    linked_children = []

    if request.user.is_student_user():
        student = getattr(request.user, 'student_profile', None)
        if not student:
            messages.error(request, "No student profile is linked to your account.")
            return redirect('dashboard')
    elif request.user.is_parent_user():
        parent_profile = getattr(request.user, 'parent_profile', None)
        if parent_profile:
            linked_children = list(parent_profile.students.filter(school=request.school))
            requested_child_id = request.GET.get('student_id')
            if requested_child_id:
                student = next((c for c in linked_children if str(c.id) == str(requested_child_id)), None)
                if not student:
                    messages.error(request, "Unauthorized student selection.")
                    return redirect('my_attendance')
            elif linked_children:
                student = linked_children[0]
        if not student:
            messages.error(request, "No linked students found for your parent account.")
            return redirect('dashboard')
    elif request.user.is_school_admin() or request.user.is_teacher_user() or request.user.is_super_admin():
        student_id = request.GET.get('student_id')
        if student_id:
            if request.user.is_super_admin() and not request.school:
                student = get_object_or_404(Student, pk=student_id)
            else:
                student = get_object_or_404(Student, pk=student_id, school=request.school)
        else:
            return redirect('attendance_report')
    else:
        messages.error(request, "Access denied.")
        return redirect('dashboard')

    if request.school and student.school_id != request.school.id and not request.user.is_super_admin():
        messages.error(request, "Tenant school mismatch.")
        return redirect('dashboard')

    today = date.today()
    try:
        month = int(request.GET.get('month', today.month))
        if month < 1 or month > 12:
            month = today.month
    except (TypeError, ValueError):
        month = today.month

    try:
        year = int(request.GET.get('year', today.year))
        if year < 2000 or year > 2100:
            year = today.year
    except (TypeError, ValueError):
        year = today.year

    # Compute previous & next month for quick arrows
    if month == 1:
        prev_month, prev_year = 12, year - 1
    else:
        prev_month, prev_year = month - 1, year

    if month == 12:
        next_month, next_year = 1, year + 1
    else:
        next_month, next_year = month + 1, year

    # Fetch selected month's records
    month_records = list(
        StudentAttendance.objects.filter(
            school=student.school,
            student=student,
            date__month=month,
            date__year=year,
        ).select_related('marked_by').order_by('-date')
    )
    record_by_date = {r.date: r for r in month_records}

    # Build Sunday-first monthly calendar matrix
    cal = calendar.Calendar(firstweekday=6)
    calendar_weeks = []
    for week in cal.monthdatescalendar(year, month):
        week_cells = []
        for d in week:
            rec = record_by_date.get(d) if d.month == month else None
            week_cells.append({
                'date': d,
                'day_num': d.day,
                'in_month': d.month == month,
                'is_today': d == today,
                'is_sunday': d.weekday() == 6,
                'record': rec,
                'status': rec.status if rec else None,
                'status_label': rec.get_status_display() if rec else None,
                'remarks': rec.remarks if rec else '',
            })
        calendar_weeks.append(week_cells)

    # Monthly summary stats
    month_total = len(month_records)
    month_present = sum(1 for r in month_records if r.status == 'P')
    month_absent = sum(1 for r in month_records if r.status == 'A')
    month_late = sum(1 for r in month_records if r.status == 'L')
    month_leave = sum(1 for r in month_records if r.status == 'LE')
    month_half = sum(1 for r in month_records if r.status == 'H')
    month_pct = round((month_present / month_total) * 100, 1) if month_total > 0 else (100.0 if month_total == 0 else 0.0)

    # Overall summary stats
    all_records = StudentAttendance.objects.filter(school=student.school, student=student)
    overall_total = all_records.count()
    overall_present = all_records.filter(status='P').count()
    overall_absent = all_records.filter(status='A').count()
    overall_other = overall_total - overall_present - overall_absent
    overall_pct = round((overall_present / overall_total) * 100, 1) if overall_total > 0 else 100.0

    month_choices = [(m, calendar.month_name[m]) for m in range(1, 13)]
    year_choices = list(range(today.year - 2, today.year + 2))

    return render(request, 'attendance/my_attendance.html', {
        'student': student,
        'linked_children': linked_children,
        'month': month,
        'year': year,
        'month_name': calendar.month_name[month],
        'prev_month': prev_month,
        'prev_year': prev_year,
        'next_month': next_month,
        'next_year': next_year,
        'month_choices': month_choices,
        'year_choices': year_choices,
        'calendar_weeks': calendar_weeks,
        'month_records': month_records,
        'month_total': month_total,
        'month_present': month_present,
        'month_absent': month_absent,
        'month_late': month_late,
        'month_leave': month_leave,
        'month_half': month_half,
        'month_pct': month_pct,
        'overall_total': overall_total,
        'overall_present': overall_present,
        'overall_absent': overall_absent,
        'overall_other': overall_other,
        'overall_pct': overall_pct,
        'today': today,
    })
