import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, fill_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_color}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'''
        <w:tcMar {nsdecls("w")}>
            <w:top w:w="{top}" w:type="dxa"/>
            <w:bottom w:w="{bottom}" w:type="dxa"/>
            <w:left w:w="{left}" w:type="dxa"/>
            <w:right w:w="{right}" w:type="dxa"/>
        </w:tcMar>
    ''')
    tcPr.append(tcMar)

def create_document():
    doc = docx.Document()
    
    # Page setup - 1 inch margins
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)
        
        # Header / Footer
        header = section.header
        hp = header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hrun = hp.add_run("ALLENIOM UTILITIES  |  DER PROGRAM OFFICE  |  PRE-APPLICATION DETERMINATION")
        hrun.font.name = "Calibri"
        hrun.font.size = Pt(8.5)
        hrun.font.color.rgb = RGBColor(120, 120, 120)
        
        footer = section.footer
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        frun = fp.add_run("Case Ref: PREAPP-2025-07-ALN108  ·  Elderpine Substation / Feeder ALN-108  ·  Page ")
        frun.font.name = "Calibri"
        frun.font.size = Pt(8.5)
        frun.font.color.rgb = RGBColor(120, 120, 120)

    # Styles
    style_normal = doc.styles['Normal']
    style_normal.font.name = 'Calibri'
    style_normal.font.size = Pt(11)
    style_normal.font.color.rgb = RGBColor(30, 30, 30)
    style_normal.paragraph_format.line_spacing = 1.15
    style_normal.paragraph_format.space_after = Pt(6)

    # Document Header / Letterhead
    p_org = doc.add_paragraph()
    r_org = p_org.add_run("ALLENIOM UTILITIES — DISTRIBUTION OPERATIONS")
    r_org.font.name = 'Calibri'
    r_org.font.size = Pt(14)
    r_org.font.bold = True
    r_org.font.color.rgb = RGBColor(0, 51, 102) # Deep Navy
    p_org.paragraph_format.space_after = Pt(2)

    p_div = doc.add_paragraph()
    r_div = p_div.add_run("DISTRIBUTED ENERGY RESOURCE (DER) PROGRAM OFFICE\nDistribution Planning & Interconnection Studies Group\n4200 Veldmere Boulevard, Halston, Alleron 01HA  ·  (612) 555-0100  ·  der.program@alleniom.com")
    r_div.font.name = 'Calibri'
    r_div.font.size = Pt(9.5)
    r_div.font.color.rgb = RGBColor(100, 100, 100)
    p_div.paragraph_format.space_after = Pt(12)

    # Divider line
    p_rule = doc.add_paragraph()
    p_rule.paragraph_format.space_after = Pt(14)
    r_rule = p_rule.add_run("―" * 55)
    r_rule.font.color.rgb = RGBColor(0, 51, 102)
    r_rule.font.size = Pt(14)
    r_rule.font.bold = True

    # Memorandum Header Block
    title_p = doc.add_paragraph()
    r_title = title_p.add_run("PRE-APPLICATION CAPACITY DETERMINATION & FORMAL RESPONSE")
    r_title.font.name = 'Calibri'
    r_title.font.size = Pt(15)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(0, 51, 102)
    title_p.paragraph_format.space_after = Pt(10)

    # Metadata Table
    meta_table = doc.add_table(rows=6, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_table.autofit = False

    meta_data = [
        ("Date of Issuance:", "July 14, 2025 (Transmitted in advance of August 15, 2025 Program Milestone)"),
        ("Applicant / Developer:", "Northline Renewables LLC (Attn: Peter Ashford, Director of Project Development)"),
        ("Subject Facility:", "Elderpine Solar I — 3.0 MW-AC (3.9 MW-DC) Pure-Generation Solar PV"),
        ("Point of Interconnection:", "Feeder ALN-108 (13.2 kV), Elderpine Substation Service Area"),
        ("Case Tracking Reference:", "PREAPP-2025-07-ALN108 (Case Disposition: CLOSED as of 07/14/2025)"),
        ("Governing Framework:", "Alleniom Utilities APUC Electric Tariff Vol. III §12; Standards DIS-01 Rev 4, SRP-3 Rev 3")
    ]

    for idx, (label, val) in enumerate(meta_data):
        row = meta_table.rows[idx]
        cell_lbl, cell_val = row.cells[0], row.cells[1]
        cell_lbl.width = Inches(2.2)
        cell_val.width = Inches(4.3)
        
        p_l = cell_lbl.paragraphs[0]
        r_l = p_l.add_run(label)
        r_l.bold = True
        r_l.font.size = Pt(10)
        r_l.font.color.rgb = RGBColor(0, 51, 102)
        p_l.paragraph_format.space_after = Pt(2)

        p_v = cell_val.paragraphs[0]
        r_v = p_v.add_run(val)
        r_v.font.size = Pt(10)
        p_v.paragraph_format.space_after = Pt(2)
        
        set_cell_background(cell_lbl, "F2F5F8")
        set_cell_background(cell_val, "FFFFFF")
        set_cell_margins(cell_lbl, top=60, bottom=60, left=100, right=100)
        set_cell_margins(cell_val, top=60, bottom=60, left=100, right=100)

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # Section 1: Executive Call & Capacity Determination
    h1 = doc.add_paragraph()
    r_h1 = h1.add_run("1. Executive Determination & Official Call on the 3.0 MW Request")
    r_h1.font.name = 'Calibri'
    r_h1.font.size = Pt(13)
    r_h1.font.bold = True
    r_h1.font.color.rgb = RGBColor(0, 51, 102)

    # Determination Callout Box
    callout = doc.add_table(rows=1, cols=1)
    callout.alignment = WD_TABLE_ALIGNMENT.CENTER
    c_cell = callout.rows[0].cells[0]
    c_cell.width = Inches(6.5)
    set_cell_background(c_cell, "FFF4E5") # Light amber/orange warning
    set_cell_margins(c_cell, top=140, bottom=140, left=180, right=180)

    p_call = c_cell.paragraphs[0]
    r_c1 = p_call.add_run("OFFICIAL PROGRAM OFFICE DETERMINATION:\n")
    r_c1.bold = True
    r_c1.font.size = Pt(11)
    r_c1.font.color.rgb = RGBColor(180, 70, 0)
    r_c2 = p_call.add_run("CAPACITY CONSTRAINED — REQUESTED 3.0 MW FIGURE IS NOT CURRENTLY AVAILABLE.\n")
    r_c2.bold = True
    r_c2.font.size = Pt(12)
    r_c2.font.color.rgb = RGBColor(180, 0, 0)
    r_c3 = p_call.add_run(
        "Based on technical queue reconciliation as of July 14, 2025, the 3.0 MW available capacity published on "
        "the 05/15/2024 Feeder Hosting Capacity Map (HCM-2024-Q2) has been superseded and eroded by higher-queued "
        "commercial interconnection applications. Net uncommitted available hosting capacity on Feeder ALN-108 as of "
        "07/14/2025 is 0.80 MW (800 kW). A 3.0 MW pure-generation project cannot be accommodated under existing feeder "
        "infrastructure without major distribution and substation system upgrades."
    )
    r_c3.font.size = Pt(10.5)

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    p_body1 = doc.add_paragraph()
    p_body1.add_run(
        "This response is issued by the Alleniom Utilities Distributed Energy Resource (DER) Program Office in formal "
        "reply to the pre-application request submitted by Northline Renewables LLC on July 2, 2025. Northline Renewables "
        "requested written confirmation of available hosting capacity for a 3.0 MW-AC pure-generation solar photovoltaic (PV) "
        "generating facility, designated as Elderpine Solar I, with an intended point of interconnection (POI) on Feeder ALN-108 "
        "operating at 13.2 kV out of Elderpine Substation."
    )

    p_body2 = doc.add_paragraph()
    p_body2.add_run(
        "The developer's request specifically cited the Alleniom Utilities Feeder Hosting Capacity Map (HCM-2024-Q2), published "
        "on May 15, 2024, which reflected 3.0 MW of published available capacity for Feeder ALN-108 based on a Distribution "
        "Planning study completed in April 2024. Northline Renewables indicated that its project was explicitly sized to sit at, "
        "rather than above, this published headroom to avoid exceeding stated feeder availability. This determination clarifies "
        "the technical standing of that figure, establishes the current queue-adjusted capacity, provides the required technical "
        "basis, and logs the closure of Case PREAPP-2025-07-ALN108 in advance of the Company's August 15, 2025 Alleron Municipal "
        "League program response milestone."
    )

    # Section 2: Technical Basis & Queue Accounting
    h2 = doc.add_paragraph()
    r_h2 = h2.add_run("2. Technical Basis: Feeder Loading & Active Queue Reconciliation")
    r_h2.font.name = 'Calibri'
    r_h2.font.size = Pt(13)
    r_h2.font.bold = True
    r_h2.font.color.rgb = RGBColor(0, 51, 102)

    p_basis1 = doc.add_paragraph()
    p_basis1.add_run(
        "In accordance with Distribution Interconnection Standard DIS-01 Rev 4 and Supplemental Review Procedure SRP-3 Rev 3, "
        "available hosting capacity on any distribution feeder is dynamic and subject to straight-line netting against active "
        "interconnection queue positions established subsequent to the underlying planning study. As stipulated in the published "
        "notes of HCM-2024-Q2 and internal Regulatory Affairs directive memo §3.7, published map figures serve as screening guidance "
        "and must be verified against current queue records before communicating capacity determinations externally."
    )

    p_basis2 = doc.add_paragraph()
    p_basis2.add_run(
        "A rigorous audit of the Alleniom Utilities Active Queue Report (as of 07/14/2025) and Distribution Planning records "
        "reveals that two material commercial DER applications were queued on Feeder ALN-108 following the April 2024 planning baseline:"
    )

    # Queue Table
    q_table = doc.add_table(rows=6, cols=6)
    q_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    q_table.autofit = False

    q_headers = ["Project ID", "Applicant / Customer", "Project Name", "Nameplate", "Queue Date", "Current Posture"]
    hdr_row = q_table.rows[0]
    for c_idx, text in enumerate(q_headers):
        cell = hdr_row.cells[c_idx]
        p = cell.paragraphs[0]
        r = p.add_run(text)
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(255, 255, 255)
        set_cell_background(cell, "003366")
        set_cell_margins(cell, top=80, bottom=80, left=80, right=80)

    q_data = [
        ("PXA-2023-0894", "Ravenford Data Services", "Ravenford Campus Rooftop PV", "1.10 MW", "11/20/2023", "ISA Executed (In Baseline)"),
        ("PXA-2024-0091", "Fenwyn Industries Corp", "Fenwyn Facility 3 Array", "0.69 MW", "04/03/2024", "Under Construction (In Baseline)"),
        ("PXA-2024-0231", "Grantwyck Solar LLC", "Grantwyck ALN-108 Field Solar", "1.20 MW", "09/18/2024", "System Impact Study (Active)"),
        ("PXA-2025-0044", "Cindermere Renewables LLC", "Cindermere Feeder Site A", "1.00 MW", "02/06/2025", "Technical Screening (Active)"),
        ("PREAPP (Proposed)", "Northline Renewables LLC", "Elderpine Solar I", "3.00 MW", "07/02/2025", "Pre-App Request (Subject of Call)")
    ]

    widths = [Inches(1.1), Inches(1.4), Inches(1.4), Inches(0.8), Inches(0.8), Inches(1.0)]

    for r_idx, row_vals in enumerate(q_data, start=1):
        row = q_table.rows[r_idx]
        for c_idx, val in enumerate(row_vals):
            cell = row.cells[c_idx]
            cell.width = widths[c_idx]
            p = cell.paragraphs[0]
            r = p.add_run(val)
            r.font.size = Pt(9)
            if r_idx == 5: # Proposed row
                r.bold = True
                set_cell_background(cell, "FFF0E0")
            elif r_idx in [3, 4]: # Post-baseline queue additions
                set_cell_background(cell, "EBF3FA")
            else:
                set_cell_background(cell, "FFFFFF")
            set_cell_margins(cell, top=50, bottom=50, left=60, right=60)

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # Capacity Accounting Equations & Summary
    p_math = doc.add_paragraph()
    p_math.add_run("Feeder Capacity Ledger & Net Headroom Calculation:\n").bold = True
    p_math.add_run(
        "• Published Available Capacity (HCM-2024-Q2 Baseline as of 05/15/2024):  3.00 MW\n"
        "• Less Higher-Queued Project 1 (PXA-2024-0231, Grantwyck Solar LLC, queued 09/18/2024):  -1.20 MW\n"
        "   → Interim Working Available Headroom per Planning Memo PLN-ALN-108-2024-10 (10/15/2024):  1.80 MW\n"
        "• Less Higher-Queued Project 2 (PXA-2025-0044, Cindermere Renewables LLC, queued 02/06/2025):  -1.00 MW\n"
        "• Current Net Available Capacity on Feeder ALN-108 as of 07/14/2025:  0.80 MW (800 kW)\n"
        "• Requested Capacity by Northline Renewables LLC:  3.00 MW\n"
        "• Capacity Deficit / Over-Subscription Margin:  -2.20 MW (Requested capacity exceeds available headroom by 275%)"
    )

    # Section 3: Engineering Screening Analysis & System Impacts
    h3 = doc.add_paragraph()
    r_h3 = h3.add_run("3. System Impact Screening & Engineering Constraints")
    r_h3.font.name = 'Calibri'
    r_h3.font.size = Pt(13)
    r_h3.font.bold = True
    r_h3.font.color.rgb = RGBColor(0, 51, 102)

    p_eng1 = doc.add_paragraph()
    p_eng1.add_run(
        "Distribution Planning and Interconnection Studies evaluated the proposed 3.0 MW injection under the standard "
        "Fast-Track Technical Screens set forth in APUC Tariff §12, Standard DIS-01 Rev 4, and Supplemental Review Procedure SRP-3 Rev 3. "
        "The evaluation reveals critical barriers that preclude approval of 3.0 MW under fast-track or supplemental review:"
    )

    # Screening Criteria Points
    screens = [
        ("Screen A — Aggregate Penetration vs. Thermal Rating (FAILED): ",
         "Feeder ALN-108 is a 13.2 kV distribution circuit with a normal thermal capacity of 7.50 MVA (~328 A). Existing in-service "
         "and baseline committed DER totals 1.79 MW. Adding active queue projects (2.20 MW) and Northline's proposed 3.00 MW would result "
         "in an aggregate generation penetration of 6.99 MW, representing 93.2% of total feeder thermal rating. This exceeds the 15% "
         "feeder peak load penetration threshold and encroaches upon thermal conductor limits on the mainline 336.4 kcmil ACSR."),
        
        ("Screen D — 100% Minimum Daytime Load (MDL) Solar Backfeed (FAILED): ",
         "Per SRP-3 §4, solar generation must not exceed 100% of recorded feeder minimum daytime load (measured between 09:00 and 17:00). "
         "Feeder ALN-108 exhibits an estimated minimum daytime load of 1.40 MW. Aggregate solar generation (including existing, queued, "
         "and the proposed 3.0 MW facility) would reach 6.99 MW during peak solar hours, exceeding MDL by 5.59 MW (499% of MDL). "
         "This severe reverse power flow violates Screen D and would drive extensive backfeed into Elderpine Substation."),
        
        ("Screen E — Substation Reverse Power Flow & Ground Fault Overvoltage (FAILED): ",
         "Reverse power flow of 5.59 MW across the Elderpine Substation distribution transformer bank exceeds utility backfeed "
         "screening limits (30% transformer nameplate rating). This level of reverse flow creates severe Ground Fault Overvoltage (GFOV) "
         "exposure during transmission or distribution single-line-to-ground faults, which will require 3V0 zero-sequence overvoltage "
         "protection upgrades, breaker replacement, and Direct Transfer Trip (DTT) to maintain system safety."),
        
        ("Steady-State Voltage Rise & Regulation: ",
         "Simulated power flow indicates that a 3.0 MW pure injection at the anticipated POI would cause steady-state feeder voltage "
         "rise ΔV ≈ (P·R + Q·X)/V_nom exceeding the 3.0% rapid voltage change threshold and pushing service voltages above ANSI C84.1 "
         "Range A upper limits (+5.0%, 1.05 p.u. / 126 V base), causing customer overvoltage tripping and excessive regulator tap-changer cycling.")
    ]

    for title, desc in screens:
        p_s = doc.add_paragraph()
        r_st = p_s.add_run(f"• {title}")
        r_st.bold = True
        r_st.font.color.rgb = RGBColor(0, 51, 102)
        p_s.add_run(desc)
        p_s.paragraph_format.space_after = Pt(4)

    # Section 4: Actionable Guidance & Pathways for Northline Renewables
    h4 = doc.add_paragraph()
    r_h4 = h4.add_run("4. Applicant Options & Recommended Project Pathways")
    r_h4.font.name = 'Calibri'
    r_h4.font.size = Pt(13)
    r_h4.font.bold = True
    r_h4.font.color.rgb = RGBColor(0, 51, 102)

    p_opt = doc.add_paragraph()
    p_opt.add_run(
        "While written confirmation of 3.0 MW available capacity cannot be granted, Alleniom Utilities offers Northline Renewables "
        "three structured commercial and technical pathways to advance the Elderpine solar development:"
    )

    options = [
        ("Pathway 1: Downsizing to Stated Uncommitted Headroom (0.80 MW / 800 kW): ",
         "Northline Renewables may elect to resize Elderpine Solar I to a maximum export capacity of 800 kW-AC. At this capacity, "
         "the project matches current net feeder availability and would qualify for expedited Commercial Small-Scale screening "
         "(500 kW – 1 MW per Tariff §12.2 and DIS-01 §3). Supplemental review under SRP-3 would evaluate local voltage impacts, "
         "potentially avoiding complex substation modifications if higher-queued projects remain stable."),
        
        ("Pathway 2: Formal Application at Full 3.0 MW via Full System Impact Study Track: ",
         "If Northline Renewables intends to proceed at the full 3.0 MW-AC nameplate, it must submit a formal Interconnection Application "
         "(Form PXA) under the Medium-Scale DER category (1 MW – 5 MW). The project will be scoped for a comprehensive System Impact Study "
         "(SIS) and subsequent Facilities Study (FS). Anticipated system mitigations required for 3.0 MW interconnection include: "
         "(a) Feeder 336.4 kcmil ACSR mainline reconductoring or branch line upgrade; (b) Substation transformer reverse-flow protection "
         "and 3V0 sensing relays at Elderpine Substation; (c) Direct Transfer Trip (DTT) telemetry link between Elderpine Substation and the "
         "plant POI recloser per TCS-02; and (d) Plant-level smart inverter power factor / Volt-VAr autonomous control per IEEE 1547-2018."),
        
        ("Pathway 3: Hybrid Solar + Storage with Controlled Export (DIS-01 Rev 4 §3.6): ",
         "Northline Renewables may pair the PV array with Battery Energy Storage (BESS) governed by a UL 1741 SB / CRD certified Power "
         "Control System (PCS). Under DIS-01 §3.6, Alleniom recognizes controlled operating limits: Northline could install 3.0 MW of PV "
         "nameplate while programmatically capping net grid injection at 800 kW (storing energy during midday hours and exporting during "
         "evening peak periods), allowing full array utilization without triggering feeder distribution capacity constraints.")
    ]

    for title, desc in options:
        p_o = doc.add_paragraph()
        r_ot = p_o.add_run(f"• {title}")
        r_ot.bold = True
        r_ot.font.color.rgb = RGBColor(0, 51, 102)
        p_o.add_run(desc)
        p_o.paragraph_format.space_after = Pt(4)

    # Section 5: Program Office Case Tracking Record & Closure
    h5 = doc.add_paragraph()
    r_h5 = h5.add_run("5. Program Office Case Tracking Record & Official Case Closure")
    r_h5.font.name = 'Calibri'
    r_h5.font.size = Pt(13)
    r_h5.font.bold = True
    r_h5.font.color.rgb = RGBColor(0, 51, 102)

    p_log = doc.add_paragraph()
    p_log.add_run(
        "In accordance with DER Program Queue Management Policy POL-QM-05 Rev 3 and the Regulatory Affairs Backlog Review Directive "
        "DIR-2025-0627, the Program Office's case management system has been updated to record the definitive technical determination, "
        "log required follow-up actions, and formally close the pre-application case record as of July 14, 2025:"
    )

    # Case Tracking Table
    t_case = doc.add_table(rows=10, cols=2)
    t_case.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_case.autofit = False

    case_rows = [
        ("Case Tracking ID:", "PREAPP-2025-07-ALN108"),
        ("Applicant Name:", "Northline Renewables LLC (Peter Ashford, Director of Project Development)"),
        ("Project / Facility:", "Elderpine Solar I (3.0 MW AC / 3.9 MW DC PV, Pure Generation)"),
        ("Feeder / Substation:", "Feeder ALN-108 (13.2 kV) / Elderpine Substation"),
        ("Intake Timestamp:", "07/02/2025 (Received via der.program@alleniom.com)"),
        ("Evaluation Baseline:", "Active Queue Report & Existing DER Register as of 07/14/2025"),
        ("Case Disposition Call:", "CAPACITY CONSTRAINED / 3.0 MW UNAVAILABLE (Net Headroom = 0.80 MW)"),
        ("Official Case Status:", "CLOSED (Pre-Application Review Complete; Written Response Transmitted)"),
        ("Closure Effective Date:", "July 14, 2025 (Transmitted ahead of 08/15/2025 League response milestone)"),
        ("Assigned Case Officer:", "DER Program Manager / Distribution Planning Engineer (June Halloway)")
    ]

    for idx, (label, val) in enumerate(case_rows):
        row = t_case.rows[idx]
        cell_lbl, cell_val = row.cells[0], row.cells[1]
        cell_lbl.width = Inches(2.2)
        cell_val.width = Inches(4.3)
        
        p_l = cell_lbl.paragraphs[0]
        r_l = p_l.add_run(label)
        r_l.bold = True
        r_l.font.size = Pt(9.5)
        r_l.font.color.rgb = RGBColor(0, 51, 102)
        
        p_v = cell_val.paragraphs[0]
        r_v = p_v.add_run(val)
        r_v.font.size = Pt(9.5)
        if "CLOSED" in val:
            r_v.bold = True
            r_v.font.color.rgb = RGBColor(0, 100, 0) # Green for closed
        elif "CONSTRAINED" in val:
            r_v.bold = True
            r_v.font.color.rgb = RGBColor(180, 0, 0)
            
        set_cell_background(cell_lbl, "F2F5F8")
        set_cell_background(cell_val, "FFFFFF")
        set_cell_margins(cell_lbl, top=40, bottom=40, left=80, right=80)
        set_cell_margins(cell_val, top=40, bottom=40, left=80, right=80)

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # Logged Follow-Up Tasks
    p_fu = doc.add_paragraph()
    p_fu.add_run("Mandatory Follow-Up Actions Logged to Program Tracking:\n").bold = True
    p_fu.add_run(
        "1. External Transmittal: Deliver official copy of this determination letter to Peter Ashford (Northline Renewables LLC) "
        "via certified email (peter.ashford@northlinerenewables.com) on 07/14/2025.\n"
        "2. Priority Hosting Capacity Refresh: Formally task Distribution Planning (June Halloway / Ivo Grantham) to execute "
        "a prioritized feeder-level hosting capacity restudy for Feeder ALN-108 in accordance with Regulatory Affairs Tasking Memo §3.7 "
        "and HCM-2024-Q2 refresh-prioritization criteria (reflecting active queue entries PXA-2024-0231 and PXA-2025-0044).\n"
        "3. Technical Dialogue Scoping: Reserve calendar availability for pre-application technical dialogue meeting with Northline "
        "Renewables project engineering staff upon receipt of developer's written request.\n"
        "4. Queue Master Archival: File this determination and case log in DER Program Correspondence Archive under folder "
        "'/filesystem/Correspondence/' and document store, satisfying the pre-application requirement ahead of the 08/15/2025 League deadline.\n"
        "5. Formal Application Guidance: Provide Northline Renewables with application submittal package, fee schedules, and System "
        "Impact Study deposit guidelines should developer proceed with formal filing under Tariff §12.3."
    )

    # Sign-off Block
    doc.add_paragraph().paragraph_format.space_after = Pt(12)
    p_sig = doc.add_paragraph()
    p_sig.add_run("Submitted and Approved by:\n\n").bold = True
    p_sig.add_run(
        "/s/ DER Program Manager\n"
        "DER Program Manager, Distribution Operations\n"
        "Alleniom Utilities — DER Program Office\n"
        "der.program@alleniom.com  ·  (612) 555-0100\n\n"
        "Concurrence:\n"
        "/s/ June Halloway\n"
        "June Halloway, Distribution Planning Engineer\n"
        "Alleniom Utilities — Distribution Planning\n"
        "june.halloway@alleniom.com\n\n"
        "Copy to:\n"
        "• Harriet Ngoyi, Director, Regulatory Affairs\n"
        "• Meera Vellanki, Manager, Interconnection Studies\n"
        "• Ivo Grantham, Manager, DER Planning Group\n"
        "• Dana Whitcomb, Vice President, Distribution Operations"
    )

    doc.save("/filesystem/ALN-108_PreApplication_Response.docx")
    doc.save("/filesystem/Correspondence/ALN-108_PreApplication_Response.docx")
    print("Saved /filesystem/ALN-108_PreApplication_Response.docx and /filesystem/Correspondence/ALN-108_PreApplication_Response.docx")

if __name__ == '__main__':
    create_document()
