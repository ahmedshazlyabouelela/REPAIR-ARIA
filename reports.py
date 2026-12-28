"""Generate an editable Word report from one REPAIR run or imported snapshot."""
from __future__ import annotations

from io import BytesIO
from math import isfinite

from experiments import SCENARIOS, require_fields

SERVICES = ('power', 'water', 'telecom')
POLICY_NAMES = {'utility': 'Utility', 'first_eligible': 'First eligible bid'}
WORD_MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
RECORDING = 'repair-dashboard-recording/1'
PROVENANCE = {'replay': 'Saved simulation recording',
              'verified': 'Legacy export reproduced by the Python simulation',
              'snapshot': 'Imported final snapshot',
              'preset': 'Bundled simulation recording'}


def scalar(value, name, *, optional=False):
    if optional and value is None:
        return None
    if type(value) not in (float, int) or not isfinite(value) or value < 0:
        raise ValueError(f'Invalid run metric {name}')
    return value


def object_rows(value, limit, name):
    if not isinstance(value, list) or len(value) > limit or any(not isinstance(row, dict) for row in value):
        raise ValueError(f'Invalid {name}')
    return value


def check_service_states(values):
    if not isinstance(values, dict) or any(type(values.get(key)) is not bool for key in SERVICES):
        raise ValueError('Invalid service states')
    return values


def validate_report_input(raw):
    require_fields(raw, ('record', 'provenance'), 'report')
    record = raw.get('record')
    if not isinstance(record, dict) or not isinstance(record.get('summary'), dict):
        raise ValueError('Choose a REPAIR run to report')
    s = record['summary']
    if s.get('scenario') not in SCENARIOS:
        raise ValueError('Unknown REPAIR scenario')
    for key in ('ticks', 'tasks_completed', 'tasks_total', 'services_restored', 'energy_used',
                'messages_sent', 'messages_delivered', 'service_loss_area', 'reassignments',
                'invariant_checks', 'invariant_violations'):
        scalar(s.get(key), key)
    scalar(s.get('recovery_time_ticks'), 'recovery_time_ticks', optional=True)
    if s['ticks'] > 2000:
        raise ValueError('The report supports runs up to 2000 ticks')
    check_service_states(s.get('services'))
    for task in object_rows(record.get('tasks'), 100, 'tasks'):
        if (not isinstance(task.get('id'), str) or task.get('service') not in SERVICES
            or not isinstance(task.get('node'), str) or not isinstance(task.get('state'), str)):
            raise ValueError('Invalid repair task')
        for field in ('duration', 'progress', 'epoch'):
            scalar(task.get(field), field)
        if task['duration'] < 1 or task['progress'] > task['duration']:
            raise ValueError('Invalid task progress')
    for event in object_rows(record.get('events'), 60000, 'events'):
        if (type(event.get('tick')) is not int or not 0 <= event['tick'] <= s['ticks']
            or not isinstance(event.get('kind'), str) or not isinstance(event.get('actor'), str)
            or not isinstance(event.get('text'), str) or not isinstance(event.get('data', {}), dict)):
            raise ValueError('Invalid run event')
    for key in ('config', 'teams'):
        if not isinstance(record.get(key), dict):
            raise ValueError(f'Invalid {key}')
    if len(record['teams']) > 20:
        raise ValueError('Invalid team count')
    for team in record['teams'].values():
        if not isinstance(team, dict) or not isinstance(team.get('skills'), (list, tuple)):
            raise ValueError('Invalid repair team')
        scalar(team.get('battery'), 'battery')
    dashboard = record.get('dashboard')
    if dashboard is not None:
        if not isinstance(dashboard, dict) or dashboard.get('schema') != RECORDING:
            raise ValueError('Invalid recording schema')
        frames = object_rows(dashboard.get('frames'), 2001, 'recording frames')
        if not frames or len(frames) != s['ticks'] + 1:
            raise ValueError('Expected one frame per simulation step')
        for tick, frame in enumerate(frames):
            if frame.get('tick') != tick or not isinstance(frame.get('summary'), dict):
                raise ValueError('Invalid recording frame order')
            check_service_states(frame['summary'].get('services'))
        if frames[-1]['summary']['services'] != s['services']:
            raise ValueError('Final service states differ from the recording')
    if 'experiment' in record and not isinstance(record['experiment'], dict):
        raise ValueError('Invalid experiment information')
    object_rows(record.get('interventions', []), 10000, 'operator interventions')
    provenance = raw.get('provenance', 'replay')
    if provenance not in PROVENANCE:
        raise ValueError('Invalid report source')
    return record, PROVENANCE[provenance]


def shown(value):
    if value is None:
        return 'Unavailable'
    if isinstance(value, str):
        return value[:360]
    if type(value) is int:
        return f'{value:,}'
    if type(value) is float:
        return f'{value:,.6g}'
    return str(value)[:360]


def outage_intervals(frames, service):
    start = None
    periods = []
    for tick, frame in enumerate(frames):
        if not frame['summary']['services'][service]:
            if start is None:
                start = tick
        elif start is not None:
            periods.append((start, tick, False))
            start = None
    if start is not None:
        periods.append((start, frames[-1]['tick'], True))
    return periods


def heading(document, value):
    document.add_heading(value, level=1)


def add_table(document, labels, rows, widths, *, keep_together=False):
    from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    table = document.add_table(rows=1, cols=len(labels))
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, width in enumerate(widths):
        table.columns[i].width = Inches(width)
    repeat = OxmlElement('w:tblHeader')
    table.rows[0]._tr.get_or_add_trPr().append(repeat)
    for idx, values in enumerate((labels, *rows)):
        row = table.rows[0] if idx == 0 else table.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        for i, (value, cell) in enumerate(zip(values, row.cells)):
            cell.width = Inches(widths[i])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            shade = OxmlElement('w:shd')
            shade.set(qn('w:fill'), '222B39' if idx == 0 else 'EFF2F6' if idx % 2 else 'FFFFFF')
            cell._tc.get_or_add_tcPr().append(shade)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.keep_with_next = keep_together and idx < len(rows)
            run = p.add_run(shown(value))
            run.font.size = Pt(9)
            run.font.bold = idx == 0
            run.font.color.rgb = RGBColor.from_string('FFFFFF' if idx == 0 else '273244')
    spacer = document.add_paragraph()
    spacer.paragraph_format.space_after = Pt(0)
    spacer.paragraph_format.line_spacing = Pt(4)
    spacer.add_run(' ').font.size = Pt(4)


def run_status(record):
    dashboard = record.get('dashboard') or {}
    if dashboard.get('outcome') == 'incomplete':
        return 'Finished with unresolved work or service interruptions'
    if dashboard.get('outcome') == 'ready':
        return 'Ready to start'
    if dashboard.get('outcome') == 'in_progress':
        return 'In progress at export'
    summary = record['summary']
    if summary['tasks_completed'] == summary['tasks_total'] and all(summary['services'].values()):
        return 'All repairs complete and all services available'
    return 'Outstanding repairs or services at export'


def event_detail(event):
    data = event.get('data', {})
    if event['kind'] in ('THERMAL_TRIPPED', 'THERMAL_RESET') and data.get('temp_c') is not None:
        reading = shown(data['temp_c'])
        source = str(data.get('source', 'recorded')).upper()
        return f'{event["text"]} at {reading} °C ({source})'
    return event['text']


def build_report(record, provenance):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    summary = record['summary']
    scenario = summary['scenario']
    dashboard = record.get('dashboard') or {}
    exp = record.get('experiment') or {}
    frames = dashboard.get('frames', [])
    document = Document()
    document.core_properties.title = f'REPAIR {scenario.title()} Simulation Report'
    document.core_properties.author = 'REPAIR · AI314 Agent Based Systems'
    document.core_properties.subject = 'Multi-Agent Infrastructure Recovery Simulator'
    sec = document.sections[0]
    sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
    sec.left_margin, sec.right_margin = Inches(0.72), Inches(0.72)
    sec.top_margin, sec.bottom_margin = Inches(0.76), Inches(0.7)
    for name in ('Normal', 'Title', 'Heading 1'):
        style = document.styles[name]
        style.font.name = 'Calibri'
    document.styles['Normal'].font.size = Pt(10.5)
    document.styles['Normal'].font.color.rgb = RGBColor.from_string('273244')
    document.styles['Normal'].paragraph_format.space_after = Pt(6)
    document.styles['Title'].font.size = Pt(32)
    document.styles['Title'].font.bold = True
    document.styles['Title'].font.color.rgb = RGBColor(0, 0, 0)
    title_format = document.styles['Title'].element.get_or_add_pPr()
    border = title_format.find(qn('w:pBdr'))
    if border is not None:
        title_format.remove(border)
    document.styles['Heading 1'].font.size = Pt(15)
    document.styles['Heading 1'].font.color.rgb = RGBColor.from_string('8B5717')
    header = sec.header.paragraphs[0]
    run = header.add_run('REPAIR    /    SIMULATION LAB')
    run.bold = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor.from_string('8B5717')
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run('AI314    /    REPAIR    /    ').font.size = Pt(9)
    page = OxmlElement('w:fldSimple')
    page.set(qn('w:instr'), 'PAGE')
    footer._p.append(page)

    document.add_paragraph('REPAIR Simulation Report', 'Title')
    name = exp.get('name')
    document.add_paragraph(shown(name if isinstance(name, str) else scenario.title()) + '   ·   ' + provenance)
    document.add_paragraph(
        f'{run_status(record)}. At Step {summary["ticks"]}, '
        f'{summary["tasks_completed"]} of {summary["tasks_total"]} repairs were complete '
        f'and {summary["services_restored"]} of 3 services were available.'
    )
    if scenario == 'shortage' and not summary['services']['water']:
        document.add_paragraph(
            'Water remained unavailable in this run. The inventory and event trace below show '
            'whether mechanical spares were denied.'
        )
    if summary.get('recovery_time_ticks') is not None:
        document.add_paragraph(
            f'The recorded recovery interval was {summary["recovery_time_ticks"]} ticks '
            'from a team failure to renewed work on its task.'
        )
    if any(event['kind'] == 'THERMAL_TRIPPED' for event in record['events']):
        document.add_paragraph(
            'The thermal interlock isolated simulated power. Water and telecom rely on '
            'the power state in this model.'
        )

    heading(document, 'Run Metrics')
    add_table(document, ('Measure', 'Observed value', 'Measure', 'Observed value'), [
        ('Simulation steps', summary['ticks'], 'Energy used', f'{shown(summary["energy_used"])} units'),
        ('Service loss', f'{shown(summary["service_loss_area"])} demand-ticks',
         'Messages', f'{summary["messages_sent"]} sent / {summary["messages_delivered"]} delivered'),
        ('Assignment reopens', summary['reassignments'], 'Recovery interval',
         (f'{summary["recovery_time_ticks"]} ticks' if summary.get('recovery_time_ticks') is not None else 'Unavailable')),
        ('Runtime checks', summary['invariant_checks'], 'Invariant violations', summary['invariant_violations']),
    ], (1.63, 1.73, 1.62, 1.83))
    if len(frames) > 1:
        heading(document, 'Service Restoration')
        rows = []
        for key, label in zip(SERVICES, ('Power', 'Water', 'Telecom')):
            intervals = outage_intervals(frames, key)
            first_available = next((f['tick'] for f in frames if f['summary']['services'][key]), None)
            down = sum(end - start for start, end, _ in intervals)
            periods = ', '.join(f'{start}–{end}' + (' open' if ongoing else '')
                                for start, end, ongoing in intervals) or 'None'
            rows.append((label, 'Available' if summary['services'][key] else 'Down',
                         first_available, down, periods))
        add_table(document, ('Service', 'Final state', 'First up step', 'Down ticks', 'Outage step ranges'),
                  rows, (1.0, 1.04, 1.06, 1.0, 2.71))
        document.add_paragraph(
            'Down ticks are calculated over the saved frames. Service loss uses demand weights '
            'of 100 (power), 80 (water), and 60 (telecom).'
        )
    else:
        heading(document, 'Final Service State')
        add_table(document, ('Service', 'State at export'),
                  [(key.title(), 'Available' if summary['services'][key] else 'Down') for key in SERVICES],
                  (2.4, 4.41))
        document.add_paragraph('Outage intervals require at least two saved steps.')

    heading(document, 'Repairs')
    if record['tasks']:
        add_table(document, ('Task', 'Service', 'Site', 'Progress', 'Epoch', 'Completed Step'), [
            (t['id'], t['service'].title(), t['node'], f'{t["progress"]}/{t["duration"]}', t['epoch'],
             t.get('completed_tick')) for t in record['tasks']
        ], (0.89, 1.05, 0.8, 1.04, 0.84, 2.19))
    else:
        document.add_paragraph('This experiment started with all assets intact.')
    heading(document, 'Teams and Inventory')
    add_table(document, ('Team', 'Skills', 'Final location', 'Battery', 'Status'), [
        (name, ', '.join(str(skill) for skill in team['skills']), team.get('position'),
         team['battery'], str(team.get('mode', '')).replace('_', ' ').title() if team.get('enabled') else 'Offline')
        for name, team in record['teams'].items()
    ], (0.94, 2.17, 1.21, 0.9, 1.59), keep_together=True)
    stock = summary.get('stock_at_depot', {})
    consumed = summary.get('consumed_parts', {})
    if isinstance(stock, dict) and isinstance(consumed, dict):
        add_table(document, ('Spare type', 'Depot stock', 'Consumed'),
                  [(part.title(), stock.get(part), consumed.get(part, 0))
                   for part in ('electrical', 'mechanical', 'telecom')], (2.58, 2.08, 2.15), keep_together=True)

    heading(document, 'Configuration')
    config = record['config']
    add_table(document, ('Scenario', 'Dispatch policy', 'Seed', 'Tick cap', 'Max message delay', 'Duplicate rate'), [
        (scenario.title(), POLICY_NAMES.get(exp.get('policy', 'utility'), 'Recorded setting'),
         config.get('seed'), config.get('max_ticks'), config.get('max_message_delay'),
         config.get('duplicate_rate'))
    ], (0.97, 1.20, 0.72, 0.84, 1.60, 1.48))
    document.add_paragraph('A tick is a simulation unit. Battery and energy values use model units.')
    if exp:
        hardware_in_use = any(action.get('source') == 'esp32' for action in record.get('interventions', []))
        document.add_paragraph(
            f'Thermal threshold: {shown(exp.get("thermal_threshold_c"))} °C. '
            + ('This run contains ESP32 input.' if hardware_in_use else 'This run has no recorded ESP32 intervention.')
        )
    interventions = record.get('interventions', [])
    if interventions:
        heading(document, 'Thermal Interventions')
        add_table(document, ('Step', 'Action', 'Source', 'Temperature °C', 'Humidity %'), [
            (item.get('tick'), str(item.get('kind', '')).replace('_', ' ').title(), item.get('source'),
             item.get('temp_c'), item.get('humidity_pct'))
            for item in interventions[:30]
        ], (0.73, 1.83, 1.20, 1.48, 1.57))
    key_events = {'FAILURE_INJECTED', 'TASK_REOPENED', 'RECOVERY_PROGRESS', 'ASSIGNMENT_COMMITTED',
                  'TASK_COMPLETED', 'SERVICE_STATUS', 'THERMAL_TRIPPED', 'THERMAL_RESET',
                  'THERMAL_RESET_BLOCKED', 'RESOURCE_DENIED', 'CHARGE_STARTED', 'CHARGE_FINISHED'}
    selected = [e for e in record['events'] if e['kind'] in key_events]
    if len(selected) >= 22:
        document.add_page_break()
    heading(document, 'Event Trace')
    if len(selected) > 32:
        document.add_paragraph(
            f'The table shows the first and last 16 of {len(selected)} selected events. '
            'The JSON export contains the complete trace.'
        )
        selected = selected[:16] + selected[-16:]
    if selected:
        add_table(document, ('Event Tick', 'Actor', 'Event', 'Detail'), [
            (e['tick'], e['actor'], e['kind'].replace('_', ' ').title(), event_detail(e)) for e in selected
        ], (0.82, 1.32, 1.53, 3.14))
    else:
        document.add_paragraph('The run has no recorded repair, failure, or service change events yet.')
    result = BytesIO()
    document.save(result)
    return result.getvalue()

